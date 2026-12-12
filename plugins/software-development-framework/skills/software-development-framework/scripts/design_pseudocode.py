"""Normalize and validate Framework pseudocode without executing it."""

import ast
from io import StringIO
import keyword
import re
import tokenize

from design_sql import check_inline_sql
from design_tests import GOTO, LABEL, TEST_PREFIX, flow_marker, normalize_test_line, validate_test_cases


IDENTIFIER = r"[^\W\d]\w*"
CONTROL = re.compile(r"^(?:goto|label)\b")
CHINESE_JUMP = re.compile(rf"^(?:(如果.+?)[，,]\s*)?跳到\s+({IDENTIFIER})[。.]?$")
CONDITIONAL_JUMP = re.compile(r"^如果.*[，,]\s*跳到")
SEMAPHORE_OPERATIONS = {"P", "V", "wait", "signal"}
CHINESE_SEMAPHORE = {"等待信号量": "wait", "释放信号量": "signal"}
STRUCTURED = re.compile(
    r"^(?:" + "|".join(keyword.kwlist) + r"|match(?=\s)|case(?=\s))\b"
    r"|^(?:@|\.\.\.$|[^\W\d]\w*\s*(?:[(.\[]|:(?!:)|(?:\*\*|//|<<|>>|[+\-*/%@&|^])?=(?!=)))\s*"
)


def validate_inline_code(fragment, expect_expression):
    if expect_expression:
        tree = ast.parse(fragment, mode="eval")
    elif check_inline_sql(fragment):
        return
    else:
        tree = ast.parse(fragment)
        if len(tree.body) != 1 or any(hasattr(tree.body[0], field) for field in ("body", "cases")):
            raise SyntaxError("expected one expression or simple statement")
    validate_semaphore_operations(tree)


def expand_inline_code(body):
    if "`" not in body:
        return body

    protected = set()
    try:
        for token in tokenize.generate_tokens(StringIO(body).readline):
            if token.type in {tokenize.STRING, tokenize.COMMENT}:
                protected.update(range(token.start[1], token.end[1]))
    except (IndentationError, tokenize.TokenError):
        # The line may be prose, with Python fragments inside it.
        pass
    ticks = [index for index, char in enumerate(body) if char == "`" and index not in protected]
    if len(ticks) % 2:
        raise SyntaxError("unclosed inline code")

    parts = []
    previous = 0
    expect_expression = (
        (body.startswith("如果") and body.endswith((":", "：")))
        or CONDITIONAL_JUMP.match(body)
        or body.startswith("验证")
    )
    for start, end in zip(ticks[::2], ticks[1::2]):
        fragment = body[start + 1:end].strip()
        if not fragment:
            raise SyntaxError("empty inline code")
        try:
            validate_inline_code(fragment, expect_expression)
        except SyntaxError as error:
            raise SyntaxError(f"invalid inline code: {error.msg}") from error
        parts.extend((body[previous:start], fragment))
        previous = end + 1
    parts.append(body[previous:])
    return "".join(parts)


def normalize_import(body):
    if explicit := re.fullmatch(r"从\s+([.\w]+)\s+引入\s+(.+)", body):
        source, names = explicit.groups()
    elif shorthand := re.fullmatch(r"引入\s+(.+)", body):
        source, names = "_framework_shorthand", shorthand[1]
    elif body.startswith("引入") or re.match(r"^从\s+[.\w]+\s+引入", body):
        raise SyntaxError("invalid import statement")
    else:
        return body
    return f"from {source} import {names.replace('、', ',').replace('，', ',')}"


def normalize_control(body, original):
    jump = CHINESE_JUMP.fullmatch(body)
    if jump:
        if jump[1]:
            inline = re.match(r"如果\s*`([^`]+)`\s*[，,]", original)
            condition = inline[1].strip() if inline else "_framework_business_condition"
            return f"if ({condition}): {GOTO}({jump[2]!r})"
        body = f"goto {jump[2]}"
    elif body.startswith("跳到") or CONDITIONAL_JUMP.match(body):
        raise SyntaxError("expected 跳到 <label>")
    if CONTROL.match(body):
        label = re.fullmatch(rf"label\s+({IDENTIFIER}):", body)
        goto = re.fullmatch(rf"goto\s+({IDENTIFIER})", body)
        if label and not keyword.iskeyword(label[1]):
            return f"if {LABEL}({label[1]!r}):"
        if goto and not keyword.iskeyword(goto[1]):
            return f"{GOTO}({goto[1]!r})"
        raise SyntaxError("expected label <name>: or goto <name>")
    if re.fullmatch(r"如果.+[:：]", body):
        if inline := re.fullmatch(r"如果\s*`([^`]+)`\s*[:：]", original):
            return f"if {inline[1].strip()}:"
        return "if _framework_business_condition:"
    if body in ("否则:", "否则："):
        return "else:"
    if body.startswith("返回"):
        return "return None"
    if body.startswith("抛出"):
        return "raise Exception"
    return None


def normalize_line(body):
    if check_inline_sql(body):
        return "_framework_business_statement"
    original = body
    body = expand_inline_code(body)
    test_line = normalize_test_line(body, original)
    if test_line is not None:
        return test_line
    for phrase, operation in CHINESE_SEMAPHORE.items():
        if body.startswith(phrase):
            reference = body[len(phrase):].strip().removesuffix("。")
            return f"{operation}({reference})"
    if body.startswith(("引入", "从")):
        body = normalize_import(body)
    control = normalize_control(body, original)
    if control is not None:
        return control
    leading_fragment = re.match(r"^`[^`]+`(.*)$", original)
    if leading_fragment and re.match(r"\s*[\u3400-\u9fff，。]", leading_fragment[1]):
        return "_framework_business_statement"
    if body.startswith("#") or STRUCTURED.match(body):
        if LABEL in body or GOTO in body:
            raise SyntaxError("reserved syntax-checker name")
        return body
    return "_framework_business_statement"


def statement_blocks(node):
    """Keep sibling suites distinct, including individual except and case bodies."""
    for field, children in ast.iter_fields(node):
        if isinstance(children, list) and children and isinstance(children[0], ast.stmt):
            yield (node, field), children
        elif field in {"handlers", "cases"}:
            for branch in children:
                yield from statement_blocks(branch)


def protects_jumps(node):
    if not isinstance(node, (ast.With, ast.AsyncWith)):
        return False
    for item in node.items:
        target = item.context_expr
        if isinstance(target, ast.Call):
            name = getattr(target.func, "id", getattr(target.func, "attr", None))
            if name in ("transaction", "parallel"):
                return True
    return False


def validate_jumps(tree):
    """A goto may stay in its block or leave ordinary blocks within one function."""
    labels = {}
    jumps = []

    def walk(node, function=None, scopes=(), protected=()):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            function = None if isinstance(node, ast.ClassDef) else node
            scopes = protected = ()
        if isinstance(node, ast.If) and (name := flow_marker(node.test, LABEL)) is not None:
            if function is None:
                raise SyntaxError("label must be inside a function", ("", node.lineno, 1, ""))
            key = function, name
            if key in labels:
                raise SyntaxError(f"duplicate label {name}", ("", node.lineno, 1, ""))
            labels[key] = scopes, protected
        if isinstance(node, ast.Expr) and (name := flow_marker(node.value, GOTO)) is not None:
            if function is None:
                raise SyntaxError("goto must be inside a function", ("", node.lineno, 1, ""))
            jumps.append((function, name, scopes, protected, node.lineno))

        for block, statements in statement_blocks(node):
            child_scopes = scopes + (block,)
            boundaries = protected + (block,) if protects_jumps(node) else protected
            for statement in statements:
                walk(statement, function, child_scopes, boundaries)

    walk(tree)
    for function, name, scopes, protected, line in jumps:
        target = labels.get((function, name))
        if target is None:
            raise SyntaxError(f"unknown label {name}", ("", line, 1, ""))
        target_scopes, target_protected = target
        if protected != target_protected:
            raise SyntaxError("goto crosses a transaction or parallel block boundary", ("", line, 1, ""))
        if scopes[:len(target_scopes)] != target_scopes:
            raise SyntaxError("goto enters a different block", ("", line, 1, ""))


def validate_semaphore_operations(tree):
    statements = {node.value for node in ast.walk(tree) if isinstance(node, ast.Expr)}
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call) or not isinstance(node.func, ast.Name):
            continue
        operation = node.func.id
        if operation not in SEMAPHORE_OPERATIONS:
            continue
        if (node not in statements or len(node.args) != 1 or node.keywords
                or not isinstance(node.args[0], (ast.Name, ast.Attribute, ast.Subscript))):
            raise SyntaxError(
                f"{operation} must be a standalone statement with one semaphore reference",
                ("", node.lineno, 1, ""),
            )


def validate_pseudocode(text):
    """Return test names mapped to source lines and whether the block defines behavior."""
    normalized = []
    for line_number, line in enumerate(text.splitlines(), 1):
        prefix = line[:len(line) - len(line.lstrip())]
        if prefix.strip(" "):
            raise SyntaxError("use spaces for indentation", ("", line_number, 1, ""))
        try:
            body = line.strip()
            normalized.append(prefix + normalize_line(body) if body else "")
        except SyntaxError as error:
            raise SyntaxError(error.msg, ("", line_number, 1, line)) from error
    code = "\n".join(normalized)
    tree = ast.parse(code)
    cases = validate_test_cases(tree)
    compile(tree, "<pseudocode>", "exec", dont_inherit=True)
    if not tree.body:
        raise SyntaxError("empty pseudocode block")
    validate_jumps(tree)
    validate_semaphore_operations(tree)
    return cases, any(is_behavior(node) for node in tree.body)


def is_behavior(node):
    if isinstance(node, (ast.Import, ast.ImportFrom, ast.Pass)):
        return False
    if isinstance(node, ast.AnnAssign):
        return node.value is not None
    if isinstance(node, ast.Expr) and isinstance(node.value, ast.Constant):
        return False
    if isinstance(node, (ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)):
        return not node.name.startswith(TEST_PREFIX) and any(is_behavior(child) for child in node.body)
    if isinstance(node, (
        ast.If, ast.For, ast.AsyncFor, ast.While, ast.Try, ast.With, ast.AsyncWith,
        ast.Match, ast.ExceptHandler, ast.match_case,
    )) or type(node).__name__ == "TryStar":
        return any(
            is_behavior(child) for child in ast.iter_child_nodes(node)
            if isinstance(child, (ast.stmt, ast.ExceptHandler, ast.match_case))
        )
    return True
