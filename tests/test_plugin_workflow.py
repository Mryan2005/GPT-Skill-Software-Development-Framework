import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest


ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / "plugins/software-development-framework/skills/software-development-framework/scripts"
BEHAVIOR = """## checkout.submit R001
```pseudocode
def submit():
    提交失败时保留表单。
test preserves_form:
    when:
        submit_invalid_form()
    then:
        验证表单内容保持原值。
```
"""
CHECKS = {"format": "markdown", "dialect": None, "require_tests": False, "require_behavior": False}
UML = """class 订单系统(System):
    ...
class 顾客(Actor):
    参与 提交订单
class 提交订单(UseCase):
    属于 订单系统
"""


class WorkflowTests(unittest.TestCase):
    def run_script(self, name, *args, source=b"", env=None):
        return subprocess.run(
            [sys.executable, "-B", str(SCRIPTS / name), *args],
            input=source, capture_output=True, env=env,
        )

    def test_utf8_bom_and_marked_prose_under_ascii_locale(self):
        env = {**os.environ, "LC_ALL": "C", "PYTHONUTF8": "0", "PYTHONCOERCECLOCALE": "0"}
        result = self.run_script(
            "check_design_syntax.py", "--format", "pseudocode", "-",
            source="\ufeffdef f():\n    `reserve()` 嘅結果記為 remaining。\n".encode(), env=env,
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        result = self.run_script(
            "check_design_syntax.py", "--require-tests", "--require-behavior", "-",
            source=("\ufeff" + BEHAVIOR).encode(), env=env,
        )
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_checks_malformed_control_and_acceptance(self):
        cases = {
            "def f():\n    remaining %=\n": b"invalid syntax",
            "def f():\n    `订单` = 创建订单(\n": b"never closed",
            "def f():\n    \u5982\u679c `stock = 2`\uff0c\u8df3\u5230 invalid\u3002\n    label invalid:\n        return 0\n": b"invalid inline code",
            "def f():\n    \u5982\u679c `wait(gate)` \u5605\u8a71\uff1a\n        return 0\n": b"standalone",
            "test x:\n    when:\n        ...\n    then:\n        assert ready\n": b"needs an action",
            "test x:\n    when:\n        return run()\n    then:\n        assert ready\n": b"exits before then",
            "test x:\n    when:\n        run()\n    then:\n        assert True\n": b"at least one",
            "test x:\n    when:\n        run()\n    then:\n        def unused():\n            assert ready\n": b"at least one",
        }
        for candidate, diagnostic in cases.items():
            with self.subTest(candidate=candidate):
                result = self.run_script(
                    "check_design_syntax.py", "--format", "pseudocode", "-", source=candidate.encode()
                )
                self.assertEqual(result.returncode, 1, result.stderr)
                self.assertIn(diagnostic, result.stderr)

    def test_guarded_explicit_failure_is_an_assertion(self):
        result = self.run_script(
            "check_design_syntax.py", "--format", "pseudocode", "--require-tests", "-",
            source=b"test report_error:\n    when:\n        status = submit()\n    then:\n        if status != 200:\n            assert False, 'unexpected status'\n",
        )
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_design_gates_reject_cases_that_cannot_observe_an_error(self):
        def design(action, assertion):
            return ("## quota.reserve R001\n```pseudocode\n"
                    "def reserve():\n    最多预留 4 件。\n"
                    f"test caps_reservation:\n    when:\n{action}\n    then:\n{assertion}\n```\n")

        reserve = "        result = reserve()"
        observe = "        验证 `result.total == 4`。"
        variants = {
            "valid": (reserve, observe, None),
            "natural language": (reserve, "        验证预留总数为四。", None),
            "guarded failure": (reserve, "        if result.total != 4:\n            assert False", None),
            "inline guarded failure": (reserve, "        如果 `result.total != 4`：\n            assert False", None),
            "dead branch": (reserve, "        if False:\n            assert result.total == 4", "reachable"),
            "dead inline branch": (reserve, "        如果 `False`：\n            assert result.total == 4", "reachable"),
            "always true tuple": (reserve, "        assert (result.total == 4, 'max four')", "nontrivial"),
            "literal comparison": (reserve, "        assert 4 == 4", "nontrivial"),
            "short circuit": (reserve, "        assert result.total == 4 or True", "nontrivial"),
            "inline tautology": (reserve, "        验证 `True`。", "nontrivial"),
            "dead action": ("        if False:\n            result = reserve()", observe, "needs an action"),
            "early exit": (reserve, "        if 2 < 4:\n            return\n" + observe, "reachable"),
            "unconditional failure": (reserve, "        assert False\n" + observe, "reachable"),
            "goto skips assertion": (reserve, f"        goto done\n{observe}\n        label done:\n            pass", "reachable"),
            "goto skips action": (f"        跳到 done。\n{reserve}\n        label done:\n            pass", observe, "needs an action"),
            "true conditional goto": (reserve, f"        如果 `True`，跳到 done。\n{observe}\n        label done:\n            pass", "reachable"),
            "false conditional goto": (reserve, f"        如果 `False`，跳到 done。\n{observe}\n        label done:\n            pass", None),
            "goto bypasses early exit": ("        goto run\n        return\n        label run:\n            result = reserve()", observe, None),
        }
        for label, (action, assertion, diagnostic) in variants.items():
            with self.subTest(label=label):
                content = design(action, assertion)
                syntax = self.run_script("check_design_syntax.py", "--require-tests", "--require-behavior", "-",
                                         source=content.encode())
                packet = {
                    "design": content, "evidence": [],
                    "requirements": [{"id": "R001", "source": "最多四", "text": "最多预留四件", "status": "confirmed"}],
                    "coverage": {"R001": {"section": "quota.reserve", "tests": ["caps_reservation"]}},
                }
                review = self.run_script("review_design_logic.py", "--check-coverage", "--require-tests", "-",
                                         source=json.dumps(packet).encode())
                receipt = json.loads(review.stdout)
                if diagnostic:
                    self.assertEqual(syntax.returncode, 1, syntax.stderr)
                    self.assertIn(diagnostic.encode(), syntax.stderr)
                    self.assertEqual(review.returncode, 1, review.stdout)
                    self.assertIn(diagnostic, receipt["diagnostics"][0]["message"])
                    self.assertIsNone(receipt["review_thread"])
                else:
                    self.assertEqual(syntax.returncode, 0, syntax.stderr)
                    self.assertEqual(review.returncode, 0, review.stdout)
                    self.assertEqual(receipt["verdict"], "coverage-only")

    def test_uml_references_and_markdown_behavior(self):
        for model, exit_code in (
            (UML, 0),
            (UML.replace("参与 提交订单", "参与 未声明"), 1),
            (UML.replace("参与 提交订单", "参与 订单系统"), 1),
            (UML + "class 顾客(Actor):\n    ...\n", 1),
            (UML.replace("    属于 订单系统\n", ""), 1),
        ):
            result = self.run_script(
                "check_design_syntax.py", "--format", "uml", "-", source=model.encode()
            )
            self.assertEqual(result.returncode, exit_code, result.stderr)
        for body, diagnostic in (
            (BEHAVIOR.replace("pseudocode", "pseudocde"), b"pseudocode fence label"),
            (BEHAVIOR.replace("def submit():\n    提交失败时保留表单。\n", ""), b"needs behavior"),
            (BEHAVIOR.replace("def submit():\n    提交失败时保留表单。", "class Order:\n    id: str"), b"needs behavior"),
            (BEHAVIOR.replace("    提交失败时保留表单。", "    if ready:\n        pass"), b"needs behavior"),
        ):
            result = self.run_script(
                "check_design_syntax.py", "--require-tests", "--require-behavior", "-",
                source=body.encode(),
            )
            self.assertEqual(result.returncode, 1, result.stderr)
            self.assertIn(diagnostic, result.stderr)

    def test_requirements_survive_restart_and_partial_edit(self):
        with TemporaryDirectory() as home:
            env = {**os.environ, "CODEX_HOME": home}

            def intake(*args, changes=None, project=ROOT):
                return self.run_script(
                    "design_intake.py", "--project", str(project), *args,
                    env=env, source=json.dumps(changes, ensure_ascii=False).encode(),
                )

            task = json.loads(intake("new").stdout)["task"]
            changes = [
                {"source": "30 秒，失败保留已填内容", "text": "30 秒超时", "status": "confirmed"},
                {"source": "30 秒，失败保留已填内容", "text": "失败保留已填内容", "status": "confirmed"},
                {"source": "暂不支持退款", "text": "退款不在范围内", "status": "excluded"},
            ]
            first = json.loads(intake("update", task, "0", changes=changes).stdout)
            amendment = [{"id": "R001", "source": "改为 45 秒", "text": "45 秒超时", "status": "confirmed"}]
            self.assertEqual(intake("update", task, "1", changes=amendment).returncode, 0)
            self.assertEqual(intake("update", task, "1", changes=amendment).returncode, 1)
            restored = json.loads(intake("show", task).stdout)
            self.assertEqual(restored["revision"], 2)
            self.assertEqual(restored["items"][0]["text"], "45 秒超时")
            self.assertEqual(restored["items"][1:], first["items"][1:])
            self.assertEqual(intake("show", task, project=ROOT.parent).returncode, 1)

    def test_pass_receipts_are_bound_to_design_and_evidence(self):
        with TemporaryDirectory() as directory:
            folder = Path(directory)
            packet = folder / "packet.json"
            logic = folder / "logic.json"
            syntax = folder / "syntax.json"
            source = BEHAVIOR.encode()
            packet.write_text(json.dumps({"design": BEHAVIOR, "evidence": []}), encoding="utf-8")
            source_hash = hashlib.sha256(source).hexdigest()
            receipt = {"verdict": "pass", "review_thread": "independent"}
            syntax.write_text(json.dumps({**receipt, "sha256": source_hash, "checks": CHECKS}), encoding="utf-8")
            logic.write_text(json.dumps({
                **receipt, "sha256": hashlib.sha256(packet.read_bytes()).hexdigest(),
                "design_sha256": source_hash,
            }), encoding="utf-8")

            def verify(content, *checks):
                return self.run_script(
                    "verify_design_receipts.py", str(packet), str(logic), str(syntax), *checks, "-", source=content,
                )

            self.assertEqual(verify(source).returncode, 0)
            self.assertIn(b"required format, dialect and checks", verify(source, "--require-behavior").stderr)
            detailed = {**CHECKS, "require_tests": True}
            syntax.write_text(json.dumps({**receipt, "sha256": source_hash, "checks": detailed}))
            self.assertIn(b"logic receipt does not require", verify(source, "--require-tests").stderr)
            logic.write_text(json.dumps({**json.loads(logic.read_text()), "require_tests": True}))
            self.assertEqual(verify(source, "--require-tests").returncode, 0)
            syntax.write_text(json.dumps({**receipt, "sha256": source_hash, "checks": CHECKS}))
            self.assertNotEqual(verify(source + b"\n").returncode, 0)
            packet.write_text(json.dumps({"design": BEHAVIOR, "evidence": ["amended"]}), encoding="utf-8")
            self.assertNotEqual(verify(source).returncode, 0)

    def test_save_review_matches_current_checkpoint_and_completeness(self):
        with TemporaryDirectory() as directory:
            folder = Path(directory)
            env = {**os.environ, "CODEX_HOME": directory}
            intake = ("--project", str(ROOT))
            task = json.loads(self.run_script("design_intake.py", *intake, "new", env=env).stdout)["task"]
            entries = [
                {"source": "保留表单", "text": "失败保留表单", "status": "confirmed"},
                {"source": "退款延期", "text": "退款延期", "status": "deferred"},
            ]
            checkpoint = self.run_script(
                "design_intake.py", *intake, "update", task, "0",
                source=json.dumps(entries).encode(), env=env,
            )
            requirements = json.loads(checkpoint.stdout)["items"]
            packet, logic, syntax = (folder / name for name in ("packet", "logic", "syntax"))
            source = BEHAVIOR.encode()
            source_hash = hashlib.sha256(source).hexdigest()
            receipt = {"verdict": "pass", "review_thread": "independent"}
            syntax.write_text(json.dumps({**receipt, "sha256": source_hash, "checks": CHECKS}))

            def verify(candidate, scope):
                packet.write_text(json.dumps({"design": BEHAVIOR, "requirements": candidate}))
                logic.write_text(json.dumps({
                    **receipt, "sha256": hashlib.sha256(packet.read_bytes()).hexdigest(),
                    "design_sha256": source_hash,
                }))
                return self.run_script(
                    "verify_design_receipts.py", str(packet), str(logic), str(syntax),
                    *intake, "--task", task, "--scope", scope, "-", source=source, env=env,
                )

            self.assertEqual(verify(requirements, "complete").returncode, 0)
            self.assertEqual(verify(requirements[:1], "section").returncode, 0)
            self.assertIn(b"missing checkpoint requirements: R002", verify(requirements[:1], "complete").stderr)
            updated = {**requirements[0], "text": "失败清空表单"}
            change = self.run_script(
                "design_intake.py", *intake, "update", task, "1",
                source=json.dumps([updated]).encode(), env=env,
            )
            self.assertEqual(change.returncode, 0)
            self.assertIn(b"R001: reviewed requirement differs", verify(requirements, "complete").stderr)

    def test_dev_handoff_binds_the_reviewed_design_and_different_sessions(self):
        with TemporaryDirectory() as directory:
            folder = Path(directory)
            design, packet, syntax, logic, handoff = (folder / name for name in
                                                     ("design", "packet", "syntax", "logic", "handoff"))
            design.write_text(BEHAVIOR, encoding="utf-8")
            packet.write_text(json.dumps({"design": BEHAVIOR}), encoding="utf-8")
            design_hash = hashlib.sha256(design.read_bytes()).hexdigest()
            syntax.write_text(json.dumps({
                "verdict": "pass", "sha256": design_hash, "review_thread": "syntax-review",
                "checks": {**CHECKS, "require_tests": True, "require_behavior": True},
            }))
            logic.write_text(json.dumps({
                "verdict": "pass", "sha256": hashlib.sha256(packet.read_bytes()).hexdigest(),
                "design_sha256": design_hash, "review_thread": "logic-review", "require_tests": True,
            }))
            seal = ["seal", str(design), str(packet), str(syntax), str(logic),
                    "--designer", "design-author", "--authorization-reference", "user request"]
            result = self.run_script("prepare_dev_handoff.py", *seal)
            self.assertEqual(result.returncode, 0, result.stderr)
            handoff.write_bytes(result.stdout)
            handoff_hash = hashlib.sha256(handoff.read_bytes()).hexdigest()

            def verify(developer):
                return self.run_script("prepare_dev_handoff.py", "verify", str(handoff),
                                       "--expected", handoff_hash, "--developer", developer)

            self.assertEqual(verify("dev-author").returncode, 0)
            self.assertIn(b"different agent session", verify("design-author").stderr)
            handoff.write_bytes(handoff.read_bytes() + b" ")
            self.assertIn(b"does not match", verify("dev-author").stderr)
            design.write_text(BEHAVIOR + "\nchanged", encoding="utf-8")
            self.assertNotEqual(self.run_script("prepare_dev_handoff.py", *seal).returncode, 0)

    def test_external_skeletons_need_receipts_for_the_exact_reviewed_sources(self):
        with TemporaryDirectory() as directory:
            folder = Path(directory)
            design, packet, syntax, logic, bundle, saved = (folder / name for name in
                                                            ("design", "packet", "syntax", "logic", "proof", "handoff"))
            python = "def submit():\n    raise NotImplementedError\n"
            native = "class Form {}\n"
            design.write_text(BEHAVIOR, encoding="utf-8")
            packet.write_text(json.dumps({"design": BEHAVIOR, "artifacts": {"form.py": python, "Form.java": native}}))
            design_hash = hashlib.sha256(design.read_bytes()).hexdigest()
            syntax.write_text(json.dumps({"verdict": "pass", "sha256": design_hash, "review_thread": "design-syntax",
                                          "checks": {**CHECKS, "require_tests": True, "require_behavior": True}}))
            logic.write_text(json.dumps({"verdict": "pass", "require_tests": True, "design_sha256": design_hash,
                                         "sha256": hashlib.sha256(packet.read_bytes()).hexdigest(),
                                         "review_thread": "logic-reviewer"}))
            source = folder / "Form.java"
            source.write_text(native, encoding="utf-8")
            command = (sys.executable, "-c", "import pathlib,sys; assert pathlib.Path(sys.argv[1]).read_text()",
                       "{source}")
            checked = self.run_script("check_native_skeleton.py", str(source), "--", *command)
            self.assertEqual(checked.returncode, 0, checked.stderr)
            python_receipt = {"verdict": "pass", "sha256": hashlib.sha256(python.encode()).hexdigest(),
                              "checks": {**CHECKS, "format": "python"}, "review_thread": "source-syntax"}
            receipts = {"form.py": python_receipt, "Form.java": json.loads(checked.stdout)}
            seal = ("seal", str(design), str(packet), str(syntax), str(logic),
                    "--designer", "designer", "--authorization-reference", "user request")
            save = (str(packet), str(logic), str(syntax), "--require-tests", "--require-behavior", str(design))
            for tool, args in (("prepare_dev_handoff.py", seal), ("verify_design_receipts.py", save)):
                with self.subTest(tool=tool):
                    missing = self.run_script(tool, *args)
                    self.assertIn(b"missing syntax receipts", missing.stderr)
                    bundle.write_text(json.dumps({**receipts, "form.py": {**python_receipt, "sha256": "stale"}}))
                    stale = self.run_script(tool, *args, "--artifact-receipts", str(bundle))
                    self.assertIn(b"reviewed skeleton bytes", stale.stderr)
                    bundle.write_text(json.dumps({**receipts, "form.py": {**python_receipt, "checks": CHECKS}}))
                    wrong_format = self.run_script(tool, *args, "--artifact-receipts", str(bundle))
                    self.assertIn(b"source format", wrong_format.stderr)
                    bundle.write_text(json.dumps(receipts))
                    valid = self.run_script(tool, *args, "--artifact-receipts", str(bundle))
                    self.assertEqual(valid.returncode, 0, valid.stderr)
                    if tool == "prepare_dev_handoff.py":
                        saved.write_bytes(valid.stdout)
            verified = self.run_script("prepare_dev_handoff.py", "verify", str(saved), "--expected",
                                       hashlib.sha256(saved.read_bytes()).hexdigest(), "--developer", "developer")
            self.assertEqual(verified.returncode, 0, verified.stderr)
            handoff = json.loads(saved.read_bytes())
            handoff["artifact_receipts"]["Form.java"]["exit_code"] = 1
            saved.write_text(json.dumps(handoff))
            rejected = self.run_script("prepare_dev_handoff.py", "verify", str(saved), "--expected",
                                       hashlib.sha256(saved.read_bytes()).hexdigest(), "--developer", "developer")
            self.assertIn(b"successful check", rejected.stderr)

    def test_native_syntax_receipt_rejects_a_changed_candidate(self):
        with TemporaryDirectory() as directory:
            source = Path(directory) / "Form.java"
            source.write_text("class Form {}\n", encoding="utf-8")
            check = "import pathlib,sys; pathlib.Path(sys.argv[1]).write_text('class Different {}')"
            result = self.run_script("check_native_skeleton.py", str(source), "--", sys.executable,
                                     "-c", check, "{source}")
            self.assertEqual(result.returncode, 2, result.stderr)
            self.assertIn("candidate source changed", json.loads(result.stdout)["diagnostic"])

    def test_bound_dev_handoff_rechecks_new_requirements_without_a_task_argument(self):
        with TemporaryDirectory() as directory:
            folder = Path(directory)
            env = {**os.environ, "CODEX_HOME": directory}
            project = ("--project", directory)
            intake = self.run_script("design_intake.py", *project, "new", env=env)
            task = json.loads(intake.stdout)["task"]
            original = {"source": "展示四项候选", "text": "上限为四项", "status": "confirmed"}
            revision = self.run_script(
                "design_intake.py", *project, "update", task, "0",
                source=json.dumps([original]).encode(), env=env,
            )
            self.assertEqual(revision.returncode, 0, revision.stderr)
            requirement = json.loads(revision.stdout)["items"][0]
            design, packet, syntax, logic, handoff = (folder / name for name in
                                                     ("design", "packet", "syntax", "logic", "handoff"))
            design.write_text(BEHAVIOR, encoding="utf-8")
            packet.write_text(json.dumps({
                "design": BEHAVIOR, "requirements": [requirement],
                "coverage": {"R001": {"tests": ["approved-case"]}},
            }), encoding="utf-8")
            design_hash = hashlib.sha256(design.read_bytes()).hexdigest()
            syntax.write_text(json.dumps({
                "verdict": "pass", "sha256": design_hash, "review_thread": "syntax-review",
                "checks": {**CHECKS, "require_tests": True, "require_behavior": True},
            }))
            logic.write_text(json.dumps({
                "verdict": "pass", "sha256": hashlib.sha256(packet.read_bytes()).hexdigest(),
                "design_sha256": design_hash, "review_thread": "logic-review", "require_tests": True,
            }))
            sealed = self.run_script(
                "prepare_dev_handoff.py", *project, "--task", task, "seal", str(design), str(packet),
                str(syntax), str(logic), "--designer", "design-author", "--authorization-reference", "user request",
                env=env,
            )
            self.assertEqual(sealed.returncode, 0, sealed.stderr)
            self.assertEqual(json.loads(sealed.stdout)["task"], task)
            handoff.write_bytes(sealed.stdout)
            args = ("verify", str(handoff), "--expected", hashlib.sha256(sealed.stdout).hexdigest(),
                    "--developer", "dev-author")
            self.assertIn(b"provide --project", self.run_script("prepare_dev_handoff.py", *args, env=env).stderr)
            self.assertEqual(self.run_script("prepare_dev_handoff.py", *project, *args, env=env).returncode, 0)
            mapping = folder / "mapping"
            mapping.write_text(json.dumps({"R001": {"approved-case": ["valid"]}}))
            run_test = (
                "import pathlib,sys;"
                "pathlib.Path(sys.argv[1]).write_text('<testsuite><testcase name=\"valid\"/></testsuite>')"
            )
            replay = (
                *project, "--map", str(mapping), "--handoff", str(handoff),
                "--handoff-sha256", hashlib.sha256(sealed.stdout).hexdigest(),
                "--developer", "dev-author", "--", sys.executable, "-c", run_test, "{junit}",
            )
            fresh = self.run_script("verify_dev_coverage.py", *replay, env=env)
            self.assertEqual(fresh.returncode, 0, fresh.stderr)
            self.assertEqual(json.loads(fresh.stdout)["task"], task)
            changed = {**requirement, "source": "展示两项候选", "text": "上限为两项"}
            revision = self.run_script(
                "design_intake.py", *project, "update", task, "1",
                source=json.dumps([changed]).encode(), env=env,
            )
            self.assertEqual(revision.returncode, 0, revision.stderr)
            rejected = self.run_script("prepare_dev_handoff.py", *project, *args, env=env)
            self.assertEqual(rejected.returncode, 1)
            self.assertIn(b"reviewed requirement differs from the current checkpoint", rejected.stderr)
            stale_run = self.run_script("verify_dev_coverage.py", *replay, env=env)
            self.assertEqual(stale_run.returncode, 1)
            stale = json.loads(stale_run.stdout)
            self.assertIsNone(stale["test_exit_code"])
            self.assertIn("reviewed requirement differs from the current checkpoint", stale["diagnostic"])

    def test_detailed_logic_review_rejects_unmapped_requirement_even_with_other_tests(self):
        candidate = {
            "design": BEHAVIOR + "\n核对标题和完整的范围。\n",
            "requirements": [{"id":"R001","source":"失败保留表单","text":"保留表单","status":"confirmed"}],
            "coverage": {"R001":{"section":"checkout.submit","tests":[],"verification":"核对标题和完整的范围。"}},
            "evidence": [],
        }
        result = self.run_script(
            "review_design_logic.py", "--require-tests", "-", source=json.dumps(candidate).encode(),
        )
        self.assertEqual(result.returncode, 1)
        receipt = json.loads(result.stdout)
        self.assertTrue(receipt["require_tests"])
        self.assertIsNone(receipt["review_thread"])
        self.assertIn("detailed design requires an acceptance case", receipt["diagnostics"][0]["message"])

    def test_detailed_static_check_covers_markdown_syntax_and_links_with_one_packet(self):
        candidate = {
            "design": BEHAVIOR,
            "requirements": [{"id": "R001", "source": "失败保留表单", "text": "保留表单", "status": "confirmed"}],
            "coverage": {"R001": {"section": "checkout.submit", "tests": ["preserves_form"]}},
            "evidence": [],
        }
        arguments = ("--check-coverage", "--require-behavior", "--require-tests", "-")

        def review(source):
            process = self.run_script("review_design_logic.py", *arguments, source=source)
            return process.returncode, json.loads(process.stdout)

        code, receipt = review(json.dumps(candidate).encode())
        self.assertEqual(code, 0, receipt)
        self.assertEqual(receipt["verdict"], "coverage-only")
        self.assertIsNone(receipt["review_thread"])
        candidate["design"] += "\n```python\ndef submit()\n    pass\n```\n"
        code, receipt = review(json.dumps(candidate).encode())
        self.assertEqual(code, 1, receipt)
        self.assertIn("expected ':'", receipt["diagnostics"][0]["message"])
        code, receipt = review(BEHAVIOR.encode())
        self.assertEqual(code, 2, receipt)
        self.assertIn("Expected a JSON review packet", receipt["diagnostics"][0]["message"])

    def test_combined_check_preserves_missing_case_id_and_design_hash(self):
        design = "## checkout.submit R001\n```pseudocode\n提交表单。\n```\n"
        candidate = {
            "design": design, "evidence": [],
            "requirements": [{"id": "R001", "source": "保留表单", "text": "保留表单", "status": "confirmed"}],
            "coverage": {"R001": {"section": "checkout.submit", "tests": ["preserves_form"]}},
        }
        result = self.run_script(
            "review_design_logic.py", "--check-coverage", "--require-behavior", "--require-tests", "-",
            source=json.dumps(candidate).encode(),
        )
        self.assertEqual(result.returncode, 1, result.stderr)
        receipt = json.loads(result.stdout)
        self.assertEqual(receipt["design_sha256"], hashlib.sha256(design.encode()).hexdigest())
        self.assertIn("R001: acceptance case preserves_form", receipt["diagnostics"][0]["message"])

    def test_missing_coverage_is_rejected_before_independent_model(self):
        candidate = {
            "design": BEHAVIOR + "\n```text\ntest missing_case:\n```\n", "evidence": [],
            "requirements": [
                {"id": "R001", "source": "失败保留表单", "text": "失败保留输入", "status": "confirmed"},
                {"id": "R002", "source": "异常不刷新", "text": "异常不刷新列表", "status": "confirmed"},
            ],
            "coverage": {"R001": {"section": "checkout.submit", "tests": ["missing_case"]}},
        }
        result = self.run_script("review_design_logic.py", "-", source=json.dumps(candidate).encode())
        self.assertEqual(result.returncode, 1, result.stderr)
        receipt = json.loads(result.stdout)
        self.assertEqual(receipt["verdict"], "fail")
        self.assertIsNone(receipt["review_thread"])
        messages = [item["message"] for item in receipt["diagnostics"]]
        self.assertTrue(any("missing_case" in message for message in messages))
        self.assertTrue(any("R002" in message for message in messages))


if __name__ == "__main__":
    unittest.main()
