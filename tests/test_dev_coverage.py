from contextlib import redirect_stdout
import hashlib
import io
import json
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch


SCRIPTS = (
    Path(__file__).resolve().parents[1]
    / "plugins/software-development-framework/skills/software-development-framework/scripts"
)


class DevCoverageTests(unittest.TestCase):
    def run_acceptance(self, cases, mapping, *requirement_ids, exit_code=0, intake_entries=None, design=None):
        with TemporaryDirectory() as directory:
            folder = Path(directory)
            env = {**os.environ, "CODEX_HOME": directory}
            path = folder / "map.json"
            path.write_text(mapping if isinstance(mapping, str) else json.dumps(mapping), encoding="utf-8")
            scope = [argument for identifier in requirement_ids for argument in ("--requirement", identifier)]
            if design:
                design_path = folder / "design.json"
                design_path.write_text(json.dumps(design), encoding="utf-8")
                scope += ["--design", str(design_path)]
            if intake_entries:
                intake = [sys.executable, "-B", str(SCRIPTS / "design_intake.py"), "--project", directory]
                initial = subprocess.check_output(intake + ["new"], env=env)
                task = json.loads(initial)["task"]
                subprocess.run(
                    intake + ["update", task, "0"], env=env, input=json.dumps(intake_entries).encode(),
                    capture_output=True, check=True,
                )
                scope += ["--task", task]
            report = f"<testsuite>{cases}</testsuite>" if cases is not None else ""
            runner = (
                "import pathlib, sys\n"
                "if sys.argv[2]: pathlib.Path(sys.argv[1]).write_text(sys.argv[2])\n"
                "sys.exit(int(sys.argv[3]))"
            )
            command = [sys.executable, "-c", runner, "{junit}", report, str(exit_code)]
            result = subprocess.run(
                [sys.executable, "-B", str(SCRIPTS / "verify_dev_coverage.py"),
                 "--project", directory, "--map", str(path), *scope, "--", *command],
                env=env, capture_output=True,
            )
            self.assertTrue(result.stdout, result.stderr.decode(errors="replace"))
            return result.returncode, json.loads(result.stdout)

    def test_requires_execution_of_every_acceptance_case(self):
        cases = '<testcase classname="orders" name="valid"/><testcase classname="orders" name="invalid"><skipped/></testcase>'
        exit_code, result = self.run_acceptance(cases, {"R001": ["orders#valid", "orders#invalid"]}, "R001", "R002")
        self.assertEqual(exit_code, 1)
        self.assertEqual(result["confirmed"], 2)
        self.assertEqual(result["passed"], 0)
        self.assertEqual(result["requirements"]["R001"]["tests"]["orders#invalid"], "skipped")
        self.assertEqual(result["requirements"]["R002"]["status"], "unverified")

    def test_failed_ambiguous_and_missing_cases_are_not_passed(self):
        cases = ('<testcase name="ok"/><testcase name="ok"/>'
                 '<testcase name="bad"><failure/></testcase><testcase name="broken"><error/></testcase>')
        mapping = {"A": ["ok"], "B": ["bad"], "C": ["absent"], "D": ["broken"]}
        code, receipt = self.run_acceptance(cases, mapping, *mapping)
        self.assertEqual(code, 1)
        self.assertEqual(receipt["requirements"]["A"]["tests"]["ok"], "ambiguous")
        self.assertEqual(receipt["requirements"]["B"]["status"], "failed")
        self.assertEqual(receipt["requirements"]["C"]["tests"]["absent"], "missing")
        self.assertEqual(receipt["requirements"]["D"]["status"], "failed")
        self.assertEqual(receipt["assertion_failures"], ["bad"])

    def test_disabled_gtest_entry_is_not_a_pass(self):
        cases = '<testcase classname="Orders" name="Disabled" status="notrun" result="suppressed"/>'
        code, receipt = self.run_acceptance(cases, {"R1": ["Orders#Disabled"]}, "R1")
        self.assertEqual(code, 1)
        self.assertEqual(receipt["requirements"]["R1"]["tests"], {"Orders#Disabled": "skipped"})

    def test_missing_and_malformed_reports_keep_different_partial_receipts(self):
        for cases, diagnostic in ((None, "did not produce"), ("<testcase>", "mismatched tag")):
            with self.subTest(cases=cases):
                code, receipt = self.run_acceptance(cases, {"R1": ["ok"]}, "R1", exit_code=3)
                self.assertEqual(code, 1)
                self.assertEqual(receipt["test_exit_code"], 3)
                self.assertIn(diagnostic, receipt["diagnostic"])
                self.assertNotIn("junit_sha256", receipt)
                self.assertNotIn("assertion_failures", receipt)
                if cases is None:
                    self.assertEqual(receipt["requirements"]["R1"]["tests"], {"ok": "missing"})
                else:
                    self.assertEqual(receipt["requirements"], {})
                    self.assertNotIn("confirmed", receipt)

    def test_duplicate_or_errored_assertions_cannot_witness_a_repair(self):
        cases = (
            '<testsuite xmlns="urn:junit"><testcase name="duplicate"><failure/></testcase>'
            '<testcase name="duplicate"/><testcase name="both"><failure/><error/></testcase></testsuite>'
        )
        code, receipt = self.run_acceptance(cases, {"R1": ["duplicate", "both"]}, "R1")
        self.assertEqual(code, 1)
        self.assertEqual(receipt["assertion_failures"], [])
        self.assertEqual(receipt["requirements"]["R1"]["tests"], {"duplicate": "ambiguous", "both": "failed"})

    def test_suite_error_blocks_passing_case(self):
        cases = '<testsuite errors="1"><testcase name="ok"/></testsuite>'
        code, receipt = self.run_acceptance(cases, {"R1": ["ok"]}, "R1")
        self.assertEqual(code, 1)
        self.assertEqual(receipt["passed"], 1)
        self.assertIn("failed tests or errors", receipt["diagnostic"])

    def test_explicit_junit_states_require_a_pass_and_bind_raw_report(self):
        cases = (
            '<testcase name="healthy" status="RUN" result="COMPLETED"/>'
            '<testcase name="not_executed" result="not_executed"/>'
            '<testcase name="unavailable" status="NOTRUN"/>'
            '<testcase name="failure_no_child" status="FAIL"/>'
        )
        mapping = {"A": ["healthy"], "B": ["not_executed"], "C": ["unavailable"], "D": ["failure_no_child"]}
        code, receipt = self.run_acceptance(cases, mapping, *mapping)
        self.assertEqual(code, 1)
        self.assertEqual(receipt["junit_sha256"], hashlib.sha256(
            f"<testsuite>{cases}</testsuite>".encode()
        ).hexdigest())
        self.assertEqual(receipt["requirements"]["A"]["tests"]["healthy"], "passed")
        self.assertEqual(receipt["requirements"]["B"]["tests"]["not_executed"], "unverified")
        self.assertEqual(receipt["requirements"]["C"]["tests"]["unavailable"], "skipped")
        self.assertEqual(receipt["requirements"]["D"]["tests"]["failure_no_child"], "failed")

    def test_ignores_neither_duplicate_scope_keys_nor_unmapped_failures(self):
        failure = '<testcase name="valid"/><testcase name="other"><failure/></testcase>'
        code, receipt = self.run_acceptance(failure, {"R1": ["valid"]}, "R1")
        self.assertEqual(code, 1)
        self.assertIn("failed tests", receipt["diagnostic"])
        code, receipt = self.run_acceptance(failure, '{"R1":["missing"],"R1":["valid"]}', "R1")
        self.assertEqual(code, 1)
        self.assertIn("duplicate key", receipt["diagnostic"])

    def test_checks_all_approved_case_ids(self):
        cases = '<testcase name="success"/><testcase name="rollback"/>'
        design = {"coverage": {"R1": {"tests": ["case_success", "case_rollback"]}}}
        mapping = {"R1": {"case_success": ["success"]}}
        code, receipt = self.run_acceptance(cases, mapping, "R1", design=design)
        self.assertEqual(code, 1)
        self.assertEqual(receipt["requirements"]["R1"]["cases"]["case_rollback"], {})
        mapping["R1"]["case_rollback"] = ["rollback"]
        code, receipt = self.run_acceptance(cases, mapping, "R1", design=design)
        self.assertEqual(code, 0)
        self.assertTrue(receipt["design_sha256"])
        code, receipt = self.run_acceptance(cases, mapping, "R1", design={"coverage": {"R1": None}})
        self.assertEqual(code, 1)
        self.assertIn("invalid approved design coverage", receipt["diagnostic"])

    def test_rejects_approved_design_against_a_changed_requirement(self):
        entry = {"source": "30 minutes", "text": "Expire after 30 minutes", "status": "confirmed"}
        old = {**entry, "id": "R001", "source": "15 minutes", "text": "Expire after 15 minutes"}
        design = {"requirements": [old], "coverage": {"R001": {"tests": ["after15"]}}}
        code, receipt = self.run_acceptance(
            '<testcase name="old_case"/>', {"R001":{"after15":["old_case"]}},
            intake_entries=[entry], design=design,
        )
        self.assertEqual(code, 1)
        self.assertIn("differs from the current checkpoint", receipt["diagnostic"])
        self.assertIsNone(receipt["test_exit_code"])

    def test_independent_review_rejects_inconsistent_receipt_without_starting_reviewers(self):
        packet = {
            "diff": "+change",
            "requirements": [{"id": "R1", "source":"same", "text":"same"}],
            "evidence": [{"source":"pytest", "text":"selector failed"}],
            "acceptance": {"status":"passed", "test_exit_code":0,
                           "requirements":{"R1":{"status":"passed","tests":{"case":"failed"}},
                                           "R2":{"status":"passed","tests":{"case2":"passed"}}}},
        }
        process = subprocess.run(
            [sys.executable, "-B", str(SCRIPTS / "review_dev_change.py"), "-"],
            input=json.dumps(packet).encode(), capture_output=True,
        )
        self.assertEqual(process.returncode, 1)
        result = json.loads(process.stdout)
        self.assertFalse(result["reviews"])
        self.assertIn("some acceptance tests", result["diagnostics"][0])
        self.assertTrue(any("omits acceptance requirement IDs: R2" in item for item in result["diagnostics"]))

    def test_delivery_review_requires_authoritative_handoff_and_approved_cases(self):
        with TemporaryDirectory() as directory:
            folder = Path(directory)
            site = folder / "app.js"
            site.write_text("const limit = 4;", encoding="utf-8")
            requirement = {"id": "R1", "source": "At most four", "text": "Limit to four", "status": "confirmed"}
            design = {"design": "Limit to four", "requirements": [requirement],
                      "coverage": {"R1": {"tests": ["short", "overflow"]}}}
            design_raw = json.dumps(design).encode()
            design_sha = hashlib.sha256(design_raw).hexdigest()
            handoff = folder / "handoff.json"
            handoff.write_text(json.dumps({
                "designer": "design-agent", "design_sha256": hashlib.sha256(b"Limit to four").hexdigest(),
                "packet_sha256": design_sha, "reviewed_packet": design_raw.decode(),
            }), encoding="utf-8")
            handoff_sha = hashlib.sha256(handoff.read_bytes()).hexdigest()
            packet = {
                "diff": "+const limit = 4;",
                "requirements": [{**requirement, "text": "Limit to five"}],
                "evidence": [{"source": "runner", "text": "test report"}],
                "acceptance": {
                    "status": "passed", "test_exit_code": 0, "handoff_sha256": handoff_sha, "design_sha256": design_sha,
                    "snapshot": {"app.js": hashlib.sha256(site.read_bytes()).hexdigest()},
                    "requirements": {"R1": {"status": "passed", "tests": {"case": "passed"},
                                             "cases": {"short": {"case": "passed"}}}},
                },
            }
            options = ("--handoff", str(handoff), "--handoff-sha256", handoff_sha, "--developer", "dev-agent")

            def review(*inputs):
                result = subprocess.run(
                    [sys.executable, "-B", str(SCRIPTS / "review_dev_change.py"), "--project", directory,
                     *inputs, "-"], input=json.dumps(packet).encode(), capture_output=True,
                )
                self.assertEqual(result.returncode, 2)
                receipt = json.loads(result.stdout)
                self.assertFalse(receipt["reviews"])
                return receipt["diagnostics"][0]

            self.assertIn("provide the approved handoff", review())
            self.assertIn("review requirement differs from the approved handoff", review(*options))
            packet["requirements"] = [requirement]
            self.assertIn("approved acceptance case is missing valid evidence: overflow", review(*options))
            packet["acceptance"]["handoff_sha256"] = "not-current"
            self.assertIn("acceptance evidence must come from this approved handoff", review(*options))

    def test_acceptance_and_delivery_require_approved_test_bytes(self):
        with TemporaryDirectory() as directory:
            project = Path(directory)
            app = project / "app.py"
            app.write_text("def cap(n):\n    return min(n, 4)\n", encoding="utf-8")
            original = "from app import cap\nassert cap(7) == 4\n"
            weakened = original.replace("cap(7)", "cap(4)")
            test = project / "test_app.py"
            test.write_text(original, encoding="utf-8")
            requirement = {"id": "R1", "source": "Cap at four", "text": "Cap at four", "status": "confirmed"}
            packet = {
                "design": "Cap at four", "requirements": [requirement],
                "coverage": {"R1": {"tests": ["above_limit"]}},
                "artifacts": {"cap-check.py": original}, "acceptance_sources": {"test_app.py": "cap-check.py"},
            }
            raw = json.dumps(packet).encode()
            handoff = project / "handoff.json"
            handoff.write_text(json.dumps({
                "designer": "designer", "design_sha256": hashlib.sha256(b"Cap at four").hexdigest(),
                "packet_sha256": hashlib.sha256(raw).hexdigest(), "reviewed_packet": raw.decode(),
                "artifact_receipts": {"cap-check.py": {"verdict": "pass", "review_thread": "syntax",
                                      "sha256": hashlib.sha256(original.encode()).hexdigest(),
                                      "checks": {"format": "python"}}},
            }), encoding="utf-8")
            options = ("--handoff", str(handoff), "--handoff-sha256", hashlib.sha256(handoff.read_bytes()).hexdigest(),
                       "--developer", "developer")
            mapping = project / "map.json"
            mapping.write_text(json.dumps({"R1": {"above_limit": ["above"]}}))
            report = "pathlib.Path(sys.argv[1]).write_text('<testsuite><testcase name=\"above\"/></testsuite>')"

            def run(check):
                process = subprocess.run([
                    sys.executable, "-B", str(SCRIPTS / "verify_dev_coverage.py"), "--project", directory,
                    "--map", str(mapping), "--requirement", "R1", "--snapshot", "app.py", *options,
                    "--", sys.executable, "-c", f"import pathlib,sys;{check};{report}", "{junit}",
                ], capture_output=True)
                return process.returncode, json.loads(process.stdout)

            status, receipt = run("pass")
            self.assertEqual(status, 0, receipt)
            self.assertEqual(receipt["snapshot"]["test_app.py"], hashlib.sha256(original.encode()).hexdigest())
            status, changed_while_running = run(f"pathlib.Path('test_app.py').write_text({weakened!r})")
            self.assertEqual(status, 1)
            self.assertEqual(changed_while_running["test_exit_code"], 0)
            self.assertIn("acceptance evidence is stale for: test_app.py", changed_while_running["diagnostic"])
            status, blocked = run("pass")
            self.assertEqual(status, 1)
            self.assertIsNone(blocked["test_exit_code"])
            self.assertIn("differs from the approved design: test_app.py", blocked["diagnostic"])

            receipt["snapshot"]["test_app.py"] = hashlib.sha256(weakened.encode()).hexdigest()
            review = {"diff": "+cap", "requirements": [requirement], "acceptance": receipt,
                      "evidence": [{"source": "runner", "text": "above passed"}]}
            judged = subprocess.run([
                sys.executable, "-B", str(SCRIPTS / "review_dev_change.py"), "--project", directory, *options, "-",
            ], input=json.dumps(review).encode(), capture_output=True)
            self.assertEqual(judged.returncode, 2)
            result = json.loads(judged.stdout)
            self.assertIn("differs from the approved design: test_app.py", result["diagnostics"][0])
            self.assertEqual(result["reviews"], {})

    def test_delivery_review_matches_current_intake_requirement_text(self):
        with TemporaryDirectory() as directory:
            env = {**os.environ, "CODEX_HOME": directory}
            intake = [sys.executable, "-B", str(SCRIPTS / "design_intake.py"), "--project", directory]
            task = json.loads(subprocess.check_output(intake + ["new"], env=env))["task"]
            entry = {"source": "Keep the previous list", "text": "Preserve list on failure", "status": "confirmed"}
            subprocess.run(
                intake + ["update", task, "0"], input=json.dumps([entry]).encode(), env=env,
                capture_output=True, check=True,
            )
            packet = {
                "diff": "+change", "requirements": [{"id": "R001", **entry, "text": "Clear list on failure"}],
                "evidence": [{"source": "manual", "text": "browser observation"}],
                "acceptance": {"status": "passed", "task": task, "intake_revision": 1,
                               "requirements": {"R001": {"status": "passed", "evidence": "manual observation"}}},
            }
            result = subprocess.run(
                [sys.executable, "-B", str(SCRIPTS / "review_dev_change.py"), "--project", directory, "-"],
                input=json.dumps(packet).encode(), env=env, capture_output=True,
            )
            self.assertEqual(result.returncode, 2)
            receipt = json.loads(result.stdout)
            self.assertFalse(receipt["reviews"])
            self.assertIn("review requirement differs from the current intake", receipt["diagnostics"][0])

    def test_rejects_green_run_for_changed_source_before_calling_reviewers(self):
        with TemporaryDirectory() as directory:
            project = Path(directory)
            source = project / "app.py"
            source.write_text("VERSION = 1", encoding="utf-8")
            mapping = project / "map.json"
            mapping.write_text('{"R1":["green"]}', encoding="utf-8")
            write_report = (
                "import pathlib,sys;"
                "pathlib.Path(sys.argv[1]).write_text('<testsuite><testcase name=\"green\"/></testsuite>')"
            )
            checked = subprocess.run(
                [sys.executable, "-B", str(SCRIPTS / "verify_dev_coverage.py"),
                 "--project", directory, "--map", str(mapping), "--requirement", "R1",
                 "--snapshot", "app.py", "--", sys.executable, "-c", write_report, "{junit}"],
                check=True, capture_output=True,
            )
            acceptance = json.loads(checked.stdout)
            source.write_text("VERSION = 2", encoding="utf-8")
            review = {
                "diff": "+VERSION = 2",
                "requirements": [{"id": "R1", "source": "Set the version", "text": "Set the version"}],
                "acceptance": acceptance,
                "evidence": [{"source": "acceptance test", "text": "green ran before the change"}],
            }
            judged = subprocess.run(
                [sys.executable, "-B", str(SCRIPTS / "review_dev_change.py"), "--project", directory, "-"],
                input=json.dumps(review).encode(), capture_output=True,
            )
            self.assertEqual(judged.returncode, 2)
            receipt = json.loads(judged.stdout)
            self.assertIn("acceptance evidence is stale for: app.py", receipt["diagnostics"])
            self.assertEqual(receipt["reviews"], {})

    def test_two_passes_from_the_same_session_cannot_approve_delivery(self):
        with patch.object(sys, "path", [str(SCRIPTS), *sys.path]):
            import review_dev_change
        packet = {
            "diff": "", "requirements": [{"id": "R1", "source": "保留输入", "text": "保留输入"}],
            "evidence": [{"source": "manual", "text": "提交失败后仍可见原始输入"}],
            "acceptance": {"status": "passed", "requirements": {
                "R1": {"status": "passed", "evidence": "输入保持不变"},
            }},
        }
        output = io.StringIO()
        verdict = {"verdict": "pass", "review_thread": "same-session", "diagnostics": []}
        with (patch.object(review_dev_change, "run_reviewer", return_value=verdict) as reviewers,
              patch.object(sys, "argv", ["review_dev_change.py", "-"]),
              patch.object(sys, "stdin", io.TextIOWrapper(io.BytesIO(json.dumps(packet).encode()))),
              redirect_stdout(output)):
            self.assertEqual(review_dev_change.main(), 2)
        self.assertEqual(reviewers.call_count, 2)
        receipt = json.loads(output.getvalue())
        self.assertEqual(receipt["verdict"], "blocked")
        self.assertIn("different session IDs", receipt["diagnostics"][0])

    def test_git_review_uses_snapshot_changes_for_both_reviewers(self):
        with patch.object(sys, "path", [str(SCRIPTS), *sys.path]):
            import review_dev_change
        with TemporaryDirectory() as directory:
            repository = Path(directory)
            project = repository / "nested"
            project.mkdir()

            def git(*arguments):
                return subprocess.check_output(["git", *arguments], cwd=repository).decode().strip()

            git("init", "-q")
            (project / "app.py").write_text("LIMIT = 2\n", encoding="utf-8")
            shared = project / "shared.py"
            shared.write_text("def take(items, limit): return items[:limit]\n", encoding="utf-8")
            (project / "unrelated.py").write_text("None\n", encoding="utf-8")
            git("add", ".")
            git("-c", "user.name=Test", "-c", "user.email=test@example.invalid", "commit", "-qm", "Baseline")
            base = git("rev-parse", "HEAD")
            (project / "app.py").write_text(
                "from shared import take\nLIMIT = 5\ndef preview(items): return take(items, LIMIT)\n", encoding="utf-8"
            )
            (project / "unrelated.py").write_text("unrelated_change\n", encoding="utf-8")
            (project / "new[edge].py").write_text("DEFAULT = 5", encoding="utf-8")
            snapshot = {
                path: hashlib.sha256((project / path).read_bytes()).hexdigest()
                for path in ("app.py", "new[edge].py", "shared.py")
            }
            packet = {
                "diff": "+LIMIT = 4",
                "requirements": [{"id": "R1", "source": "At most four", "text": "Limit to four"}],
                "evidence": [{"source": "manual", "text": "Checked one item"},
                             {"source": "shared.py:take", "text": shared.read_text(encoding="utf-8")}],
                "acceptance": {"status": "passed", "snapshot": snapshot,
                               "requirements": {"R1": {"status": "passed", "evidence": "One item"}}},
            }
            source = repository / "review.json"
            source.write_text(json.dumps(packet), encoding="utf-8")
            args = ["review_dev_change.py", "--project", str(project), "--base", base, str(source)]

            def review(evidence, profile):
                return {"verdict": "pass", "review_thread": profile.stem, "diagnostics": []}

            def run_review(expected_exit):
                output = io.StringIO()
                with (patch.object(review_dev_change, "review_role", side_effect=review) as reviewers,
                      patch.object(sys, "argv", args), redirect_stdout(output)):
                    self.assertEqual(review_dev_change.main(), expected_exit)
                return json.loads(output.getvalue()), reviewers

            receipt, reviewers = run_review(0)
            self.assertEqual(receipt["base_revision"], base)
            self.assertEqual(reviewers.call_count, 2)
            for call in reviewers.call_args_list:
                diff = call.args[0]["diff"]
                self.assertIn("+LIMIT = 5\n", diff)
                self.assertIn("b/new[edge].py", diff)
                self.assertIn("+DEFAULT = 5\n\\ No newline at end of file\n", diff)
                self.assertNotIn("+LIMIT = 4", diff)
                self.assertNotIn("unrelated_change", diff)
                self.assertNotIn("shared.py", diff)
                self.assertIn(packet["evidence"][1], call.args[0]["evidence"])
                self.assertEqual(receipt["diff_sha256"], hashlib.sha256(diff.encode()).hexdigest())

            # A reused dependency can invalidate the run even if the new caller did not change.
            shared.write_text("def take(items, limit): return items[-limit:]\n", encoding="utf-8")
            stale, reviewers = run_review(2)
            reviewers.assert_not_called()
            self.assertIn("acceptance evidence is stale for: shared.py", stale["diagnostics"])

    def test_repair_witness_requires_same_tests_and_reported_assertion(self):
        with TemporaryDirectory() as directory:
            folder = Path(directory)
            old_path, new_path = folder / "before.json", folder / "after.json"
            common = {"command_sha256": "a" * 64, "mapping_sha256": "d" * 64, "scope": ["R1"]}
            before = {
                **common, "status": "incomplete", "junit_sha256": "b" * 64,
                "snapshot": {"spec.py": "test-v1", "app.py": "bug"},
                "requirements": {"R1": {"tests": {"tests#button": "failed"}}},
                "assertion_failures": ["tests#button"],
            }
            after = {
                **common, "status": "passed", "junit_sha256": "c" * 64,
                "snapshot": {"spec.py": "test-v1", "app.py": "fixed"},
                "requirements": {"R1": {"tests": {"tests#button": "passed"}}},
            }

            def run():
                old_path.write_text(json.dumps(before))
                new_path.write_text(json.dumps(after))
                result = subprocess.run(
                    [sys.executable, "-B", str(SCRIPTS / "verify_dev_repair.py"), str(old_path), str(new_path),
                     "--test-file", "spec.py", "--witness", "R1", "tests#button"], capture_output=True,
                )
                return result.returncode, json.loads(result.stdout)

            self.assertEqual(run()[0], 0)
            before["assertion_failures"] = []
            status, receipt = run()
            self.assertEqual(status, 1)
            self.assertIn("reported assertion", receipt["diagnostic"])
            before["assertion_failures"] = ["tests#button"]
            after["snapshot"]["spec.py"] = "rewritten-test"
            status, receipt = run()
            self.assertEqual(status, 1)
            self.assertIn("acceptance test or fixture changed", receipt["diagnostic"])

    def test_uses_intake_for_scope_and_honors_test_process_exit(self):
        entries = [
            {"source": "ship", "text": "ship", "status": "confirmed"},
            {"source": "later", "text": "later", "status": "deferred"},
        ]
        cases = '<testcase name="ships"/>'
        code, result = self.run_acceptance(cases, {"R001": ["ships"]}, intake_entries=entries)
        self.assertEqual(code, 0)
        self.assertEqual(result["requirements"]["R002"]["status"], "deferred")
        code, result = self.run_acceptance(cases, {"R001": ["ships"]}, exit_code=4, intake_entries=entries)
        self.assertEqual(code, 1)
        self.assertEqual(result["test_exit_code"], 4)
        code, result = self.run_acceptance(cases, {}, intake_entries=entries)
        self.assertEqual(code, 1)
        self.assertEqual(result["confirmed"], 1)
        self.assertEqual(result["passed"], 0)


if __name__ == "__main__":
    unittest.main()
