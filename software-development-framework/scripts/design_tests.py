"""Normalize and check acceptance cases written in design pseudocode."""

import ast
import keyword
import re


TEST_PREFIX = "_framework_case_"
PHASE_PREFIX = "_framework_phase_"
HEADER = re.compile(r"^(?:test|测试)\s+([^\W\d]\w*)[:：]$")
PHASES = {
    "given": "given", "准备": "given",
    "when": "when", "执行": "when",
    "then": "then", "验证": "then",
}


def syntax_error(message, line):
    return SyntaxError(message, ("", line, 1, ""))


def normalize_test_line(body):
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
        return "assert True"
    return None


def phase_name(node):
    if isinstance(node, ast.If) and isinstance(node.test, ast.Name) and node.test.id.startswith(PHASE_PREFIX):
        return node.test.id[len(PHASE_PREFIX):]
    return None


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
        checks = node.body[-1]
        assertions = (child for statement in checks.body for child in ast.walk(statement))
        if not any(isinstance(child, ast.Assert) for child in assertions):
            raise syntax_error("then needs at least one assert or 验证 statement", checks.lineno)
        cases[name] = node.lineno

    for node in ast.walk(tree):
        if phase_name(node) is not None and node not in allowed_phases:
            raise syntax_error("given, when and then must be direct children of a test", node.lineno)
    return cases
