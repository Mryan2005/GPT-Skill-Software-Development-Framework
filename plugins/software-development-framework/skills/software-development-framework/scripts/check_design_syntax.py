#!/usr/bin/env python3
"""Check Framework pseudocode, Python source, and SQL without executing them."""

import argparse
import ast
from difflib import get_close_matches
from io import StringIO
import keyword
from pathlib import Path
import re
import sys
import tokenize

from design_sql import check_inline_sql, validate_sql, validate_sql_like
from design_tests import GOTO, LABEL, TEST_PREFIX, flow_marker, normalize_test_line, validate_test_cases
from design_ui import validate_ui
from design_uml import validate_uml


IDENTIFIER = r"[^\W\d]\w*"
CONTROL = re.compile(r"^(?:goto|label)\b")
CHINESE_JUMP = re.compile(rf"^(?:(如果.+?)[，,]\s*)?跳到\s+({IDENTIFIER})[。.]?$")
SEMAPHORE_OPERATIONS = {"P", "V", "wait", "signal"}
CHINESE_SEMAPHORE = {"等待信号量": "wait", "释放信号量": "signal"}
STRUCTURED = re.compile(
    r"^(?:" + "|".join(keyword.kwlist) + r"|match(?=\s)|case(?=\s))\b"
    r"|^(?:@|\.\.\.$|[^\W\d]\w*\s*(?:[(.\[]|:(?!:)|(?:\*\*|//|<<|>>|[+\-*/%@&|^])?=(?!=)))\s*"
)
FENCE = re.compile(r"^ {0,3}(`{3,}|~{3,})(.*?)\s*$")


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
        or (body.startswith("如果") and re.search(r"[，,]\s*跳到", body))
        or body.startswith("验证")
    )
    for start, end in zip(ticks[::2], ticks[1::2]):
        fragment = body[start + 1:end].strip()
        if not fragment:
            raise SyntaxError("empty inline code")
        try:
            if expect_expression:
                validate_semaphore_operations(ast.parse(fragment, mode="eval"))
            elif not check_inline_sql(fragment):
                tree = ast.parse(fragment)
                if len(tree.body) != 1 or any(
                    hasattr(tree.body[0], field) for field in ("body", "cases")
                ):
                    raise SyntaxError("expected one expression or simple statement")
                validate_semaphore_operations(tree)
        except SyntaxError as error:
            raise SyntaxError(f"invalid inline code: {error.msg}") from error
        parts.extend((body[previous:start], fragment))
        previous = end + 1
    parts.append(body[previous:])
    return "".join(parts)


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
        explicit = re.fullmatch(r"从\s+([.\w]+)\s+引入\s+(.+)", body)
        shorthand = re.fullmatch(r"引入\s+(.+)", body)
        if explicit:
            source, names = explicit.groups()
            body = f"from {source} import {names.replace('、', ',').replace('，', ',')}"
        elif shorthand:
            names = shorthand[1].replace("、", ",").replace("，", ",")
            body = f"from _framework_shorthand import {names}"
        elif body.startswith("引入") or re.match(r"^从\s+[.\w]+\s+引入", body):
            raise SyntaxError("invalid import statement")
    jump = CHINESE_JUMP.fullmatch(body)
    if jump:
        if jump[1]:
            inline = re.match(r"如果\s*`([^`]+)`\s*[，,]", original)
            condition = inline[1].strip() if inline else "_framework_business_condition"
            return f"if ({condition}): {GOTO}({jump[2]!r})"
        body = f"goto {jump[2]}"
    elif body.startswith("跳到") or (body.startswith("如果") and re.search(r"[，,]\s*跳到", body)):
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
    leading_fragment = re.match(r"^`[^`]+`(.*)$", original)
    if leading_fragment and re.match(r"\s*[\u3400-\u9fff，。]", leading_fragment[1]):
        return "_framework_business_statement"
    if body.startswith("#") or STRUCTURED.match(body):
        if LABEL in body or GOTO in body:
            raise SyntaxError("reserved syntax-checker name")
        return body
    return "_framework_business_statement"


def validate_jumps(tree):
    labels = {}
    jumps = []

    def walk(node, function=None, scopes=(), protected=()):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            function = node if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) else None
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
        for field, value in ast.iter_fields(node):
            if isinstance(value, list):
                block = (id(node), field)
                for child in value:
                    if isinstance(child, ast.stmt):
                        child_protected = protected
                        if isinstance(node, (ast.With, ast.AsyncWith)):
                            for item in node.items:
                                target = item.context_expr
                                if isinstance(target, ast.Call):
                                    call_name = getattr(target.func, "id", getattr(target.func, "attr", None))
                                    if call_name in ("transaction", "parallel"):
                                        child_protected += (block,)
                                        break
                        walk(child, function, scopes + (block,), child_protected)
                    elif isinstance(child, ast.AST):
                        walk(child, function, scopes, protected)
            elif isinstance(value, ast.AST):
                walk(value, function, scopes, protected)

    walk(tree)
    for function, name, scopes, protected, line in jumps:
        target = labels.get((function, name))
        if target is None:
            message = f"unknown label {name}"
        elif protected != target[1]:
            message = "goto crosses a transaction or parallel block boundary"
        elif scopes[:len(target[0])] != target[0]:
            message = "goto enters a different block"
        else:
            continue
        raise SyntaxError(message, ("", line, 1, ""))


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


def markdown_parts(text):
    opener = None
    for number, line in enumerate(text.splitlines(), 1):
        fence = FENCE.match(line)
        if opener is None:
            if fence:
                delimiter, info = fence.groups()
                opener = delimiter, info.split(), number
                body = []
            else:
                yield number, None, line
        elif (fence and fence[1][0] == opener[0][0]
              and len(fence[1]) >= len(opener[0]) and not fence[2].strip()):
            _, info_words, start = opener
            yield start, info_words, "\n".join(body)
            opener = None
        else:
            body.append(line)
    if opener:
        raise SyntaxError("unclosed Markdown code fence", ("", opener[2], 1, ""))


def validate_markdown(text, *, require_tests=False, require_behavior=False):
    blocks = 0
    cases = set()
    has_behavior = False
    for start, info_words, content in markdown_parts(text):
        if info_words is None:
            continue
        language = info_words[0].lower() if info_words else ""
        try:
            if language == "pseudocode":
                block_cases, block_has_behavior = validate_pseudocode(content)
                has_behavior |= block_has_behavior
                for name, line in block_cases.items():
                    if name in cases:
                        raise SyntaxError(f"duplicate test {name}", ("", line, 1, ""))
                    cases.add(name)
                blocks += 1
            elif language in {"python", "python3", "py"}:
                compile(content, "<source>", "exec", dont_inherit=True)
            elif language == "uml":
                validate_uml(content)
                blocks += 1
            elif language == "ui":
                validate_ui(content)
                blocks += 1
            elif language in {"sql", "sql-like"}:
                if len(info_words) > 2:
                    raise SyntaxError("expected at most one SQL dialect in the code fence")
                dialect = info_words[1].lower() if len(info_words) == 2 else None
                checker = validate_sql if language == "sql" else validate_sql_like
                checker(content, dialect)
                blocks += 1
            elif language and get_close_matches(language, ["pseudocode"], cutoff=0.85):
                raise SyntaxError("use the pseudocode fence label", ("", 0, 1, ""))
        except SyntaxError as error:
            raise SyntaxError(error.msg, ("", start + (1 if error.lineno is None else error.lineno), 1, "")) from error
    if not blocks:
        raise SyntaxError("no pseudocode, ui, uml, or SQL code fence found")
    if require_tests and not cases:
        raise SyntaxError("design needs at least one pseudocode test case")
    if require_behavior and not has_behavior:
        raise SyntaxError("design needs behavior in a pseudocode fence")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--format", choices=["markdown", "pseudocode", "python", "sql", "sql-like", "ui", "uml"], default="markdown"
    )
    parser.add_argument("--dialect", help="SQL dialect for --format sql or sql-like")
    parser.add_argument(
        "--require-tests", action="store_true", help="require an acceptance case in markdown or pseudocode"
    )
    parser.add_argument("--require-behavior", action="store_true", help="require behavior in pseudocode")
    parser.add_argument("file", help="path or - for standard input")
    args = parser.parse_args()
    if args.dialect and args.format not in {"sql", "sql-like"}:
        parser.error("--dialect applies to --format sql or sql-like")
    if args.require_tests and args.format not in {"markdown", "pseudocode"}:
        parser.error("--require-tests applies to --format markdown or pseudocode")
    if args.require_behavior and args.format not in {"markdown", "pseudocode"}:
        parser.error("--require-behavior applies to --format markdown or pseudocode")
    try:
        source = sys.stdin.buffer.read() if args.file == "-" else Path(args.file).read_bytes()
        content = source.decode("utf-8-sig")
        if not content.strip():
            raise SyntaxError("empty input")
        if args.format == "markdown":
            validate_markdown(content, require_tests=args.require_tests, require_behavior=args.require_behavior)
        elif args.format == "pseudocode":
            cases, has_behavior = validate_pseudocode(content)
            if args.require_behavior and not has_behavior:
                raise SyntaxError("design needs behavior in pseudocode")
            if not cases and args.require_tests:
                raise SyntaxError("design needs at least one pseudocode test case")
        elif args.format in {"sql", "sql-like"}:
            checker = validate_sql if args.format == "sql" else validate_sql_like
            checker(content, args.dialect.lower() if args.dialect else None)
        elif args.format == "uml":
            validate_uml(content)
        elif args.format == "ui":
            validate_ui(content)
        else:
            compile(content, args.file, "exec", dont_inherit=True)
    except SyntaxError as error:
        print(f"{args.file}:{error.lineno or 1}: {error.msg}", file=sys.stderr)
        return 1
    except (OSError, UnicodeError) as error:
        print(f"{args.file}: {error}", file=sys.stderr)
        return 1
    print(f"{args.file}: syntax OK")
    return 0


if __name__ == "__main__":
    sys.exit(main())
