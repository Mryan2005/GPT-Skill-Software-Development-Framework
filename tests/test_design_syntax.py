import subprocess
import sqlite3
import sys
from pathlib import Path
import unittest


CHECKER = (
    Path(__file__).resolve().parents[1]
    / "plugins/software-development-framework/skills/software-development-framework" / "scripts" / "check_design_syntax.py"
)


class DesignSyntaxTests(unittest.TestCase):
    def check(self, content, file_format="pseudocode", *, require_tests=False):
        command = [sys.executable, str(CHECKER), "--format", file_format]
        if require_tests:
            command.append("--require-tests")
        return subprocess.run(
            command + ["-"],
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
                "def f():\n    try:\n        pass\n    except A:\n        goto x\n"
                "    except B:\n        label x:\n            pass",
                "different block",
            ),
            (
                "def f(n):\n    match n:\n        case 1:\n            goto x\n"
                "        case 2:\n            label x:\n                pass",
                "different block",
            ),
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

    def test_semaphore_operations_support_pv_wait_signal_and_chinese(self):
        result = self.check(
            "def protect(gates, key):\n"
            "    P(gates[key])\n"
            "    try:\n"
            "        更新共享状态。\n"
            "    finally:\n"
            "        V(gates[key])\n"
            "    wait(gates[key])\n"
            "    signal(gates[key])\n"
            "    等待信号量 gates[key]\n"
            "    释放信号量 gates[key]。\n"
            "    self.condition.wait(1.0)\n"
        )
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_invalid_semaphore_operations_are_rejected(self):
        for statement in ("P()", "V(a, b)", "wait(sem=gate)", "signal(1)",
                          "result = wait(gate)", "等待信号量", "释放信号量 1。"):
            with self.subTest(statement=statement):
                result = self.check(f"def protect():\n    {statement}\n")
                self.assertEqual(result.returncode, 1)
                self.assertIn("-:2:", result.stderr)
                self.assertIn("one semaphore reference", result.stderr)

    def test_acceptance_cases_mix_chinese_and_python_statements(self):
        result = self.check(
            "test accepts_positive_value:\n"
            "    准备：\n"
            "        value = 2\n"
            "    when:\n"
            "        result = ensure(value)\n"
            "    验证：\n"
            "        assert result == 2\n"
            "测试 releases_permit：\n"
            "    执行：\n"
            "        P(gate)\n"
            "        V(gate)\n"
            "    then:\n"
            "        验证其他线程能进入临界区。\n",
            require_tests=True,
        )
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_rejects_incomplete_or_misplaced_acceptance_phases(self):
        for pseudocode, message in (
            ("test x:\n    when:\n        run()", "test phases"),
            ("test x:\n    then:\n        assert ok\n    when:\n        run()", "test phases"),
            ("test x:\n    when:\n        run()\n    then:\n        报告结果。", "at least one"),
            ("def f():\n    then:\n        assert ok", "direct children"),
            ("def f():\n    test x:\n        pass", "top level"),
        ):
            with self.subTest(pseudocode=pseudocode):
                result = self.check(pseudocode)
                self.assertEqual(result.returncode, 1)
                self.assertIn(message, result.stderr)

    def test_gate_requires_a_case_and_reports_duplicate_document_line(self):
        no_case = self.check("```pseudocode\n实现结账。\n```", "markdown", require_tests=True)
        self.assertEqual(no_case.returncode, 1)
        self.assertIn("at least one pseudocode test case", no_case.stderr)
        case = "```pseudocode\ntest x:\n    when:\n        run()\n    then:\n        assert ok\n```\n"
        duplicate = self.check(case * 2, "markdown", require_tests=True)
        self.assertEqual(duplicate.returncode, 1)
        self.assertIn("-:9: duplicate test x", duplicate.stderr)

    def test_prose_can_contain_checked_expressions_and_simple_code(self):
        result = self.check(
            "def reserve(stock, qty):\n"
            "    如果 `stock < qty` 嘅話：\n"
            "        就 `raise OutOfStock`。\n"
            "    把 `stock - qty` 記做 `remaining`。\n"
            "    return `remaining`\n"
            "test stock_is_preserved:\n"
            "    执行：\n"
            "        呼叫 `reserve(1, 2)`，記低拋出嘅錯誤。\n"
            "    验证：\n"
            "        验证 `error_type is OutOfStock`。\n",
            require_tests=True,
        )
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_malformed_inline_code_blocks_design_save(self):
        for line, error in (
            ("如果 `stock <` 嘅話：", "invalid inline code"),
            ("如果 `stock = 2` 嘅話：", "invalid inline code"),
            ("执行 `raise` 和 `count +`。", "invalid inline code"),
            ("用 `x = 1; y = 2` 初始化值。", "one expression or simple statement"),
            ("等到 `gate.acquire() 再继续。", "unclosed inline code"),
            ("检查 ``。", "empty inline code"),
        ):
            with self.subTest(line=line):
                result = self.check(f"```pseudocode\ndef f():\n    {line}\n```\n", "markdown")
                self.assertEqual(result.returncode, 1, result.stderr)
                self.assertTrue(result.stderr.startswith("-:3: "), result.stderr)
                self.assertIn(error, result.stderr)

    def test_backticks_in_python_strings_and_comments_are_preserved(self):
        result = self.check("message = 'a literal ` without a pair'\n# use ` in docs\n")
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_ui_mixes_layout_event_references_and_acceptance_cases(self):
        result = self.check(
            '```ui\n<main data-stack="column" data-gap="8px" data-layout="relative">\n'
            '  <form data-on-submit="Orders.filter"><input id="query" type="search"></form>\n'
            '  <p data-layout="absolute" data-top="-1rem" data-right="0">Count</p>\n'
            '</main>\n```\n'
            '```pseudocode\ntest filter_by_id:\n    when:\n        submit()\n'
            '    then:\n        assert result == expected\n```\n',
            "markdown", require_tests=True,
        )
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_ui_rejects_layout_and_event_errors(self):
        for markup, message in (
            ('<p data-layout="fixed"></p>', "flow, relative, or absolute"),
            ('<main><button data-layout="absolute"></button></main>', "positioned ancestor"),
            ('<p data-layout="relative" data-top="twelve"></p>', "must be a length"),
            ('<p data-top="8px"></p>', "requires relative or absolute"),
            ('<main data-gap="8px"></main>', "requires data-stack"),
            ('<button data-on-click="save()"></button>', "behavior reference"),
            ('<button onclick="save()"></button>', "instead of onclick"),
            ('<script>save()</script>', "unsupported UI tag"),
            ('<main><div id="dup"></div><p id="dup"></p></main>', "duplicate UI id"),
            ('<main><section></main>', "unexpected closing tag"),
            ('<section>Results', "unclosed UI tag"),
        ):
            with self.subTest(markup=markup):
                result = self.check(markup, "ui")
                self.assertEqual(result.returncode, 1)
                self.assertIn(message, result.stderr)

    def test_ui_diagnostics_point_to_the_markdown_line(self):
        result = self.check(
            '# Results\n```ui\n<main data-layout="relative">\n'
            '    <p data-layout="absolute" data-top="one"></p>\n</main>\n```\n',
            "markdown",
        )
        self.assertEqual(result.returncode, 1)
        self.assertIn("-:4: ", result.stderr)

    def test_ui_supports_chinese_forms_with_natural_position_and_placeholders(self):
        for opening in (
            '<表单 关联的函数="" 传输到的位置="" 位于相对x为1px，相对y为1px地方>',
            '<form 关联的函数="Orders.save" 传输到的位置="/api/orders" '
            '提交方式="post" 位于相对 x 为 -1rem，相对 y 为 8px 的地方>',
        ):
            with self.subTest(opening=opening):
                result = self.check(
                    opening + '<标签 对应控件="q">编号</标签>'
                    '<输入框 标识="q" 名称="query" 类型="搜索">'
                    '<button 类型="提交">保存</button></表单>',
                    "ui",
                )
                self.assertEqual(result.returncode, 0, result.stderr)

    def test_ui_natural_absolute_position_and_quoted_text(self):
        result = self.check(
            '<页面 布局="相对" title="<表单 位于相对x为坏值>">'
            '<!-- <未定义标签> 位于相对x为坏值 -->'
            '<文本 位于绝对x为50%,绝对y为0地方>状态</p></main>',
            "ui",
        )
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_ui_position_action_and_style_phrases(self):
        result = self.check(
            '<区域 在相对 title="在[文字] [这里没有动作] [不是类]">'
            '<表单 在绝对 x为-1rem，y为0 '
            '提交时调用 Orders.save，传输到 /orders?sort=id&view=list，提交方式 post '
            '绑定样式 order-form compact 位于>'
            '<按钮 类型="提交" 绑定样式 primary>保存</按钮>'
            '</表单></区域>',
            "ui",
        )
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_ui_phrases_share_the_html_validation_rules(self):
        for markup, message in (
            ('<表单 在[相对] [提交时调用 save] [form]></表单>', "without brackets"),
            ('<表单 在相对 x为坏值，y为1px></表单>', "position must be"),
            ('<表单 在绝对></表单>', "positioned ancestor"),
            ('<表单 提交时调用 save()></表单>', "behavior reference"),
            ('<表单 提交时调用></表单>', "needs one event reference"),
            ('<表单 传输到 /orders action="/other"></表单>', "duplicate attribute action"),
            ('<表单 class="c" 绑定样式 a b></表单>', "duplicate attribute class"),
        ):
            with self.subTest(markup=markup):
                result = self.check(markup, "ui")
                self.assertEqual(result.returncode, 1)
                self.assertIn(message, result.stderr)

    def test_ui_rejects_invalid_or_duplicate_chinese_attributes(self):
        for markup, message in (
            ('<表单 关联的函数="save()"></表单>', "behavior reference"),
            ('<表单 传输到的位置 action="/orders"></表单>', "duplicate attribute action"),
            ('<form action=""></form>', "non-empty destination"),
            ('<容器 传输到的位置=""></容器>', "destination on <form>"),
            ('<文本 布局="相对" 位于相对x为1px，相对y为2px地方></文本>', "duplicate attribute data-layout"),
            ('<文本 位于相对x为1px，绝对y为1px地方></文本>', "expected 位于"),
            ('<文本 位于相对x为坏值，相对y为1px地方></文本>', "expected 位于"),
            ('<文本 位于绝对x为1px，绝对y为1px地方></文本>', "positioned ancestor"),
            ('<表单 传输到的位值="/orders"></表单>', "unsupported UI attribute"),
        ):
            with self.subTest(markup=markup):
                result = self.check(markup, "ui")
                self.assertEqual(result.returncode, 1)
                self.assertIn(message, result.stderr)

    def test_embedded_sql_uses_the_sql_gate(self):
        valid = self.check("執行 `SQL[postgres] SELECT id FROM orders`。")
        invalid = self.check("執行 `SQL[postgres] SELECT id FROM`。")
        self.assertEqual(valid.returncode, 0, valid.stderr)
        self.assertEqual(invalid.returncode, 1)
        self.assertIn("invalid inline code", invalid.stderr)

    def test_sql_and_sql_like_support_crud_tables_and_cascades(self):
        result = self.check(
            "```sql postgres\n"
            "CREATE TABLE orders (id INTEGER PRIMARY KEY);\n"
            "CREATE TABLE line_items (id INTEGER, order_id INTEGER REFERENCES orders(id) "
            "ON DELETE CASCADE ON UPDATE CASCADE);\n"
            "SELECT * FROM orders;\n```\n"
            "```sql-like postgres\n"
            "建表 line_items (id INTEGER PRIMARY KEY, order_id INTEGER NOT NULL)\n"
            "为 line_items 添加外键 (order_id) 引用 orders (id) 删除时 级联 更新时 限制\n"
            "向 line_items 插入 (id、order_id) 值 (1, :order_id)\n"
            "从 line_items 查询 id 条件 order_id = :order_id\n"
            "更新 line_items 设置 note = '保留 条件 原文' 条件 id = 1\n"
            "删除 line_items 条件 id = 1\n```\n",
            "markdown",
        )
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_inline_database_statements_are_checked(self):
        result = self.check(
            "def find():\n"
            "    SQL[postgres] SELECT id FROM orders\n"
            "    类SQL[postgres] 更新 orders 设置 status = 'paid' 条件 id = :order_id\n"
            "    SQL[postgres] SELECT id FROM\n"
        )
        self.assertEqual(result.returncode, 1)
        self.assertIn("-:4:", result.stderr)

    def test_rejects_bad_dialect_collapsed_statements_and_cascade_typo(self):
        for content, message in (
            ("```sql imaginary\nSELECT 1\n```", "dialect"),
            ("```sql-like postgres\n删除 orders 条件 id = 1; SELECT 1\n```", "exactly one"),
            ("```sql-like postgres\n为 child 添加外键 (a) 引用 parent (id) 删除时 自动\n```",
             "删除时"),
            ("```sql sqlite\nCREATE TABLE child (a INT REFERENCES parent(id) ON DELETE CASCDEE);\n```",
             "-:2:"),
            ("```sql-like sqlite\n为 child 添加外键 (a) 引用 parent (id) 删除时 级联\n```",
             "CREATE TABLE"),
            ("```sql-like postgres\n删除 orders\n```", "SQL-like"),
            ("```sql postgres\nUPDATE orders SET\n```", "SET assignments"),
            ("```sql sqlite\nINSERT INTO orders\n```", "requires values"),
        ):
            with self.subTest(content=content):
                result = self.check(content, "markdown")
                self.assertEqual(result.returncode, 1, result.stdout)
                self.assertIn(message, result.stderr)

    def test_sql_validation_does_not_apply_cascade_to_existing_database(self):
        sql = "DELETE FROM orders WHERE id = 1;"
        with sqlite3.connect(":memory:") as database:
            database.executescript(
                "PRAGMA foreign_keys = ON;"
                "CREATE TABLE orders (id INTEGER PRIMARY KEY);"
                "CREATE TABLE line_items (order_id INT REFERENCES orders(id) ON DELETE CASCADE);"
                "INSERT INTO orders VALUES (1);"
                "INSERT INTO line_items VALUES (1);"
            )
            result = self.check(sql, "sql")
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(database.execute("SELECT * FROM line_items").fetchall(), [(1,)])
            database.execute(sql)
            self.assertEqual(database.execute("SELECT * FROM line_items").fetchall(), [])


if __name__ == "__main__":
    unittest.main()
