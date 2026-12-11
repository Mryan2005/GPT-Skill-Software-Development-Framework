import json
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest


SCRIPTS = (
    Path(__file__).resolve().parents[1]
    / "plugins/software-development-framework/skills/software-development-framework/scripts"
)


class DevCoverageTests(unittest.TestCase):
    def run_acceptance(self, cases, mapping, *requirement_ids, exit_code=0, intake_entries=None):
        with TemporaryDirectory() as directory:
            folder = Path(directory)
            env = {**os.environ, "CODEX_HOME": directory}
            path = folder / "map.json"
            path.write_text(json.dumps(mapping), encoding="utf-8")
            scope = [argument for identifier in requirement_ids for argument in ("--requirement", identifier)]
            if intake_entries:
                intake = [sys.executable, "-B", str(SCRIPTS / "design_intake.py"), "--project", directory]
                initial = subprocess.check_output(intake + ["new"], env=env)
                task = json.loads(initial)["task"]
                subprocess.run(
                    intake + ["update", task, "0"], env=env, input=json.dumps(intake_entries).encode(),
                    capture_output=True, check=True,
                )
                scope += ["--task", task]
            report = "<testsuite>" + cases + "</testsuite>"
            command = [sys.executable, "-c",
                       "import pathlib,sys; pathlib.Path(sys.argv[1]).write_text(sys.argv[2]); sys.exit(int(sys.argv[3]))",
                       "{junit}", report, str(exit_code)]
            result = subprocess.run(
                [sys.executable, "-B", str(SCRIPTS / "verify_dev_coverage.py"),
                 "--project", directory, "--map", str(path), *scope, "--", *command],
                env=env, capture_output=True,
            )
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
