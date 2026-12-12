#!/usr/bin/env python3
"""Run the project's acceptance tests and check each in-scope requirement."""

import argparse
from collections import Counter
from dataclasses import dataclass
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from xml.etree.ElementTree import ParseError

from design_intake import read_checkpoint, task_directory, validate_checkpoint
from dev_handoff import add_handoff_options, check_handoff_options, handoff_task, load_handoff
from dev_junit import read_results
from dev_snapshot import approved_test_snapshot, check_approved_tests, check_snapshot, snapshot_paths
from review_io import digest


def requirement_scope(intake, requested, mapping):
    if intake is None:
        return dict.fromkeys(sorted(requested), "confirmed")
    known = {item["id"]: item["status"] for item in intake["items"]}
    unknown = (requested | mapping.keys()) - known.keys()
    if unknown:
        raise ValueError("unknown requirement IDs: " + ", ".join(sorted(unknown)))
    return {identifier: status for identifier, status in known.items()
            if not requested or identifier in requested}


def validate_mapping(mapping, scope):
    if not isinstance(mapping, dict) or any(
        not identifier.strip() or not isinstance(tests, list)
        or any(not isinstance(test, str) or not test.strip() for test in tests)
        or len(set(tests)) != len(tests)
        for identifier, tests in mapping.items()
    ):
        raise ValueError("acceptance map must map requirement IDs to unique test selectors")
    surplus = mapping.keys() - scope.keys()
    if surplus:
        raise ValueError("selectors mapped outside this verification scope: " + ", ".join(sorted(surplus)))


def unique_keys(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f"duplicate key in acceptance input: {key}")
        result[key] = value
    return result


def validate_approved_requirements(approved, intake, scope):
    if not isinstance(approved, dict) or not isinstance(approved.get("requirements"), list):
        raise ValueError("approved design needs its reviewed requirements")
    confirmed = {identifier for identifier, status in scope.items() if status == "confirmed"}
    if any(not isinstance(item, dict) for item in approved["requirements"]):
        raise ValueError("invalid approved requirements")
    expected = [item for item in intake["items"] if item["id"] in confirmed]
    reviewed = [item for item in approved["requirements"] if item.get("id") in confirmed]
    if len({item["id"] for item in reviewed}) != len(reviewed):
        raise ValueError("duplicate requirement in approved design")
    validate_checkpoint({"requirements": reviewed}, {"items": expected}, complete=True)


def expand_approved_cases(mapping, scope, approved):
    coverage = approved.get("coverage") if isinstance(approved, dict) else None
    if not isinstance(coverage, dict):
        raise ValueError("approved design must contain a coverage map")
    result = {}
    for identifier in mapping.keys() - scope.keys():
        raise ValueError(f"selectors mapped outside this verification scope: {identifier}")
    for identifier, status in scope.items():
        if status != "confirmed":
            continue
        links = coverage.get(identifier, {})
        if not isinstance(links, dict):
            raise ValueError(f"{identifier}: invalid approved design coverage")
        cases = links.get("tests", [])
        if not isinstance(cases, list) or any(not isinstance(case, str) or not case for case in cases):
            raise ValueError(f"{identifier}: invalid approved design cases")
        linked = mapping.get(identifier, {})
        if not isinstance(linked, dict):
            raise ValueError(f"{identifier}: map design case IDs to test selectors")
        for case, selectors in linked.items():
            if not case.strip() or not isinstance(selectors, list) or any(
                not isinstance(selector, str) or not selector.strip() for selector in selectors
            ):
                raise ValueError(f"{identifier}: invalid test selectors for {case}")
        result[identifier] = {case: linked.get(case, []) for case in dict.fromkeys([*cases, *linked])}
        if not cases:
            result[identifier]["<missing approved acceptance case>"] = []
    return result


def acceptance_results(mapping, scope, results, approved_cases=None):
    rows = {}
    for identifier, state in scope.items():
        tests = {selector: results.get(selector, "missing") for selector in mapping.get(identifier, [])}
        if state in {"deferred", "excluded", "pending"}:
            verdict = state
        elif "failed" in tests.values():
            verdict = "failed"
        elif tests and set(tests.values()) == {"passed"} and (
            approved_cases is None or all(approved_cases.get(identifier, {}).values())
        ):
            verdict = "passed"
        else:
            verdict = "unverified"
        rows[identifier] = {"status": verdict, "tests": tests}
        if approved_cases is not None:
            rows[identifier]["cases"] = {
                case: {selector: tests[selector] for selector in selectors}
                for case, selectors in approved_cases.get(identifier, {}).items()
            }
    return rows


def parse_args():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--project", type=Path, required=True)
    cli.add_argument("--map", type=Path, required=True, help="JSON map from requirement IDs to JUnit selectors")
    cli.add_argument("--design", type=Path, help="approved design review packet with the original coverage map")
    add_handoff_options(cli)
    cli.add_argument("--snapshot", action="append", default=[], help="project-relative source, fixture, or test file covered by this run")
    cli.add_argument("--task", help="existing Framework intake task UUID")
    cli.add_argument("--requirement", action="append", default=[], help="limit this check to a specific requirement ID")
    cli.add_argument("command", nargs=argparse.REMAINDER, help="test command after --, with {junit} for the report path")
    args = cli.parse_args()
    if args.command[:1] == ["--"]:
        args.command = args.command[1:]
    if not args.command or not any("{junit}" in argument for argument in args.command[1:]):
        cli.error("provide the project test command and its {junit} output argument after --")
    check_handoff_options(cli, args)
    return args


@dataclass(frozen=True)
class AcceptancePlan:
    scope: dict
    mapping: dict
    approved_cases: dict | None
    location: Path | None
    intake: dict | None
    snapshot: dict | None


def read_approval(args, receipt):
    if args.handoff:
        handoff, design, approved = load_handoff(args.handoff, args.handoff_sha256, args.developer)
        task = handoff_task(handoff, args.task)
        receipt["handoff_sha256"] = args.handoff_sha256
        return task, design, approved
    if args.design:
        design = args.design.read_bytes()
        return args.task, design, json.loads(design.decode("utf-8-sig"), object_pairs_hook=unique_keys)
    return args.task, None, None


def prepare_acceptance(args, receipt):
    mapping_bytes = args.map.read_bytes()
    mapping = json.loads(mapping_bytes.decode("utf-8-sig"), object_pairs_hook=unique_keys)
    receipt["mapping_sha256"] = digest(mapping_bytes)
    if not isinstance(mapping, dict):
        raise ValueError("expected a JSON acceptance map")

    task, design, approved = read_approval(args, receipt)
    if not task and not args.requirement:
        raise ValueError("provide --task or the known --requirement IDs separately from the test map")
    location = task_directory(args.project, task) if task else None
    intake = read_checkpoint(location) if location else None
    if intake:
        receipt["task"] = intake["task"]
        receipt["intake_revision"] = intake["revision"]
    scope = requirement_scope(intake, set(args.requirement), mapping)
    approved_cases = None
    if design is not None:
        if intake:
            validate_approved_requirements(approved, intake, scope)
        approved_cases = expand_approved_cases(mapping, scope, approved)
        mapping = {
            identifier: list(dict.fromkeys(selector for tests in cases.values() for selector in tests))
            for identifier, cases in approved_cases.items()
        }
        receipt["design_sha256"] = digest(design)
    validate_mapping(mapping, scope)
    receipt["scope"] = list(scope)
    if not scope:
        raise ValueError("empty verification scope")

    approved_tests = approved_test_snapshot(approved) if approved is not None else {}
    paths = [*args.snapshot, *approved_tests]
    snapshot = snapshot_paths(args.project, paths) if paths else None
    check_approved_tests(approved_tests, snapshot)
    if args.snapshot:
        receipt["snapshot"] = snapshot
    return AcceptancePlan(scope, mapping, approved_cases, location, intake, snapshot)


def run_tests(project, command, receipt):
    receipt["command_sha256"] = digest(json.dumps(command, separators=(",", ":")).encode())
    with TemporaryDirectory(prefix="framework-acceptance-") as scratch:
        report = Path(scratch) / "acceptance.xml"
        invoked = [argument.replace("{junit}", str(report)) for argument in command]
        process = subprocess.run(invoked, cwd=project, stdout=sys.stderr, check=False)
        receipt["test_exit_code"] = process.returncode
        if not report.is_file():
            receipt["diagnostic"] = "test command did not produce a JUnit report"
            return {}, False
        report_bytes = report.read_bytes()
        results, suite_failed, receipt["assertion_failures"] = read_results(report_bytes)
        receipt["junit_sha256"] = digest(report_bytes)
        return results, suite_failed


def summarize_acceptance(plan, results, suite_failed, receipt):
    rows = acceptance_results(plan.mapping, plan.scope, results, plan.approved_cases)
    receipt["requirements"] = rows
    counts = Counter(row["status"] for row in rows.values())
    receipt["confirmed"] = counts["passed"] + counts["failed"] + counts["unverified"]
    receipt["passed"] = counts["passed"]
    if plan.location and read_checkpoint(plan.location) != plan.intake:
        receipt["diagnostic"] = "requirements changed while tests ran; rerun against the current revision"
    elif suite_failed:
        receipt["diagnostic"] = "the report contains failed tests or errors"
    elif (counts["passed"] and receipt["confirmed"] == counts["passed"]
          and not counts["pending"] and not receipt["test_exit_code"]):
        receipt["status"] = "passed"


def main():
    args = parse_args()
    receipt = {"status": "incomplete", "test_exit_code": None, "requirements": {}}
    try:
        plan = prepare_acceptance(args, receipt)
        results, suite_failed = run_tests(args.project, args.command, receipt)
        if plan.snapshot is not None:
            check_snapshot(args.project, plan.snapshot)
        summarize_acceptance(plan, results, suite_failed, receipt)
    except (OSError, ValueError, ParseError) as error:
        receipt["diagnostic"] = str(error)
    print(json.dumps(receipt, ensure_ascii=False))
    return 0 if receipt["status"] == "passed" else 1


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(main())
