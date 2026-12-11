import subprocess
import sys
from pathlib import Path
import unittest


CHECKER = (
    Path(__file__).resolve().parents[1]
    / "software-development-framework" / "scripts" / "check_design_syntax.py"
)


class DesignSyntaxTests(unittest.TestCase):
    def check(self, content, file_format="pseudocode"):
        return subprocess.run(
            [sys.executable, str(CHECKER), "--format", file_format, "-"],
            input=content,
            text=True,
            capture_output=True,
            check=False,
        )

    def test_mixed_grammar_and_goto(self):
        result = self.check(
            "引入 Protocol、AbstractContextManager\n"
            "从 dataclasses 引入 dataclass\n"
            "from typing import Iterable as Items\n"
            "import types\n"
            "def submit(items: Items) -> str:\n"
            "    如果没有商品，跳到 invalid。\n"
            "    with store.transaction() as tx:\n"
            "        创建订单，将 ID 记为 order_id。\n"
            "    返回 order_id。\n"
            "    label invalid:\n"
            "        抛出 InvalidRequest。"
        )
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_prose_conditions(self):
        result = self.check(
            "def decide():\n    如果请求有效：\n"
            "        返回 ok。\n    否则：\n        抛出 InvalidRequest。"
        )
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_invalid_structure_reports_source_line(self):
        for snippet in (
            "def submit()\n    返回结果。",
            "def submit():\n  if ready:\n  return 2",
            "def submit():\n\treturn 2",
            "from typing import",
            "从 dataclasses 引入",
            "引入",
        ):
            with self.subTest(snippet=snippet):
                result = self.check(snippet)
                self.assertEqual(result.returncode, 1)
                self.assertRegex(result.stderr, r"^-:\d+:")

    def test_unsafe_jump_structure_is_rejected(self):
        for snippet, message in (
            ("def f():\n    goto unknown", "unknown label"),
            ("def f():\n    label x:\n        pass\n    label x:\n        pass", "duplicate label"),
            ("def f():\n    goto x\n    if flag:\n        label x:\n            pass", "different block"),
            (
                "def f():\n    with store.transaction():\n        goto x\n    label x:\n        pass",
                "block boundary",
            ),
            (
                "def f():\n    with parallel() as group:\n        goto x\n    label x:\n        pass",
                "block boundary",
            ),
        ):
            with self.subTest(message=message):
                result = self.check(snippet)
                self.assertEqual(result.returncode, 1)
                self.assertIn(message, result.stderr)

    def test_markdown_checks_python_and_reports_document_line(self):
        result = self.check(
            "# Design\n```pseudocode\n检查库存。\n```\n"
            "```python\ndef submit()\n    pass\n```\n",
            "markdown",
        )
        self.assertEqual(result.returncode, 1)
        self.assertIn("-:6:", result.stderr)

    def test_requires_labeled_pseudocode_and_closed_fences(self):
        for content in ("# Design\n普通文本", "```pseudocode\n检查库存。"):
            result = self.check(content, "markdown")
            self.assertEqual(result.returncode, 1)

    def test_source_check_does_not_execute_code(self):
        result = self.check("raise RuntimeError('never execute this')", "python")
        self.assertEqual(result.returncode, 0, result.stderr)


if __name__ == "__main__":
    unittest.main()
