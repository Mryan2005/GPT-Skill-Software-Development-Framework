"""Normalize and check acceptance cases written in design pseudocode."""

import ast
import keyword
import operator
import re


TEST_PREFIX = "_framework_case_"
PHASE_PREFIX = "_framework_phase_"
LABEL = "_framework_syntax_label"
GOTO = "_framework_syntax_goto"
HEADER = re.compile(r"^(?:test|测试)\s+([^\W\d]\w*)[:：]$")
INLINE_ASSERTION = re.compile(r"^验证\s*`([^`]+)`\s*[。.]?$")
PHASES = {
    "given": "given", "准备": "given",
    "when": "when", "执行": "when",
    "then": "then", "验证": "then",
}
LITERAL_COMPARISONS = {
    ast.Eq: operator.eq, ast.NotEq: operator.ne, ast.Lt: operator.lt,
    ast.LtE: operator.le, ast.Gt: operator.gt, ast.GtE: operator.ge,
}
BLOCK_EXITS = (ast.Return, ast.Raise, ast.Break, ast.Continue)
DEFINITIONS = (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)


def syntax_error(message, line):
    return SyntaxError(message, ("", line, 1, ""))


def normalize_test_line(body, original):
    if TEST_PREFIX in body or PHASE_PREFIX in body:
        raise SyntaxError("reserved test syntax name")
    if re.match(r"^(?:test|测试)\s", body):
        header = HEADER.fullmatch(body)
        if not header or keyword.iskeyword(header[1]):
            raise SyntaxError("expected test <name>: or 测试 <名称>：")
        return f"def {TEST_PREFIX}{header[1]}():"

    heading = body[:-1].strip() if body.endswith((":", "：")) else None
    if heading in PHASES:
        return f"if {PHASE_PREFIX}{PHASES[heading]}:"

    if body.startswith("验证"):
        assertion = body[2:].strip().strip("。")
        if not assertion:
            raise SyntaxError("验证 requires an assertion")
        if code := INLINE_ASSERTION.fullmatch(original):
            return f"assert {code[1].strip()}"
        return f"assert {PHASE_PREFIX}prose"
    return None


def phase_name(node):
    if isinstance(node, ast.If) and isinstance(node.test, ast.Name) and node.test.id.startswith(PHASE_PREFIX):
        return node.test.id[len(PHASE_PREFIX):]
    return None


def flow_marker(node, name):
    if (isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == name
            and len(node.args) == 1 and isinstance(node.args[0], ast.Constant)
            and isinstance(node.args[0].value, str)):
        return node.args[0].value
    return None


def constant_truth(expression):
    """Return the truth of simple expressions that need no project state."""
    if isinstance(expression, ast.Constant):
        return bool(expression.value)
    if isinstance(expression, (ast.Tuple, ast.List, ast.Set)):
        if not expression.elts or any(not isinstance(item, ast.Starred) for item in expression.elts):
            return bool(expression.elts)
    if isinstance(expression, ast.Dict):
        if not expression.keys or any(key is not None for key in expression.keys):
            return bool(expression.keys)
    if isinstance(expression, ast.UnaryOp) and isinstance(expression.op, ast.Not):
        operand = constant_truth(expression.operand)
        return None if operand is None else not operand
    if isinstance(expression, ast.BoolOp):
        values = [constant_truth(value) for value in expression.values]
        decisive = isinstance(expression.op, ast.Or)
        if decisive in values:
            return decisive
        if None not in values:
            return not decisive
    if isinstance(expression, ast.Compare):
        operands = [expression.left, *expression.comparators]
        if all(isinstance(operand, ast.Constant) for operand in operands):
            try:
                return all(LITERAL_COMPARISONS[type(op)](left.value, right.value)
                           for op, left, right in zip(expression.ops, operands, operands[1:]))
            except (KeyError, TypeError):
                pass
    return None


def branch_truth(statement):
    if isinstance(statement, ast.If) and flow_marker(statement.test, LABEL) is not None:
        return True
    return constant_truth(statement.test)


def unconditional_jump(statement):
    if isinstance(statement, ast.Expr):
        return flow_marker(statement.value, GOTO)
    if isinstance(statement, ast.If):
        known = branch_truth(statement)
        if known is not None:
            branch = statement.body if known else statement.orelse
            if len(branch) == 1:
                return unconditional_jump(branch[0])
    return None


def sequential_statements(statements):
    labels = {name: index for index, statement in enumerate(statements)
              if isinstance(statement, ast.If) and (name := flow_marker(statement.test, LABEL)) is not None}
    resume_at = 0
    for index, statement in enumerate(statements):
        if index < resume_at:
            continue
        if (target := labels.get(unconditional_jump(statement), -1)) > index:
            resume_at = target
        else:
            yield statement


def block_exits(statements, exits):
    for statement in sequential_statements(statements):
        if unconditional_jump(statement) is not None:
            return False
        if isinstance(statement, exits):
            return True
        if isinstance(statement, ast.Assert) and constant_truth(statement.test) is False:
            return True
        if isinstance(statement, ast.If):
            known = branch_truth(statement)
            if ((known is False or block_exits(statement.body, exits))
                    and (known is True or block_exits(statement.orelse, exits))):
                return True
    return False


def phase_statements(statements, *, guarded=False):
    for statement in sequential_statements(statements):
        yield statement, guarded
        if isinstance(statement, (ast.If, ast.While)):
            known = branch_truth(statement)
            if known is not False:
                yield from phase_statements(statement.body, guarded=guarded or known is None)
            if known is not True:
                yield from phase_statements(statement.orelse, guarded=guarded or known is None)
        elif not isinstance(statement, DEFINITIONS):
            for field, children in ast.iter_fields(statement):
                if isinstance(children, list) and children and isinstance(children[0], ast.stmt):
                    loop = isinstance(statement, (ast.For, ast.AsyncFor))
                    yield from phase_statements(children, guarded=guarded or loop or field == "orelse")
                if field in {"handlers", "cases"}:
                    for branch in children:
                        yield from phase_statements(branch.body, guarded=True)
        if block_exits([statement], BLOCK_EXITS):
            break


def concrete_assertion(statement, guarded):
    if not isinstance(statement, ast.Assert):
        return False
    truth = constant_truth(statement.test)
    return truth is None or (guarded and truth is False)


def concrete_action(statement):
    if isinstance(statement, (ast.If, ast.While)):
        return branch_truth(statement) is None and any(
            isinstance(node, ast.Call) for node in ast.walk(statement.test)
        )
    if isinstance(statement, (ast.Pass, *DEFINITIONS)):
        return False
    return not (isinstance(statement, ast.Expr) and (
        isinstance(statement.value, ast.Constant) or flow_marker(statement.value, GOTO) is not None
    ))


def validate_test_cases(tree):
    cases = {}
    allowed_phases = set()
    for node in ast.walk(tree):
        if not isinstance(node, ast.FunctionDef) or not node.name.startswith(TEST_PREFIX):
            continue
        name = node.name[len(TEST_PREFIX):]
        if node not in tree.body:
            raise syntax_error("test must be at the top level of a pseudocode block", node.lineno)
        if name in cases:
            raise syntax_error(f"duplicate test {name}", node.lineno)
        phases = [phase_name(phase) for phase in node.body]
        if phases not in (["when", "then"], ["given", "when", "then"]):
            raise syntax_error("test phases must be given (optional), when, then", node.lineno)
        if any(phase.orelse for phase in node.body):
            raise syntax_error("test phases cannot have an else branch", node.lineno)
        for phase in node.body:
            allowed_phases.add(phase)
        action, checks = node.body[-2:]
        if block_exits(action.body, (ast.Return, ast.Raise)):
            raise syntax_error("when exits before then can run", action.lineno)
        if not any(concrete_action(statement) for statement, _ in phase_statements(action.body)):
            raise syntax_error("when needs an action beyond placeholders", action.lineno)
        if not any(concrete_assertion(statement, guarded) for statement, guarded in phase_statements(checks.body)):
            raise syntax_error("then needs at least one reachable, nontrivial assert or 验证 statement", checks.lineno)
        cases[name] = node.lineno

    for node in ast.walk(tree):
        if phase_name(node) is not None and node not in allowed_phases:
            raise syntax_error("given, when and then must be direct children of a test", node.lineno)
    return cases
