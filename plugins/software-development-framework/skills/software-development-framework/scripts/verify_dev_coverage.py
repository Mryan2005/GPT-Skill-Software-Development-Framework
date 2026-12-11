#!/usr/bin/env python3
"""Run the project's acceptance tests and check each in-scope requirement."""

import argparse
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from xml.etree import ElementTree

from design_intake import read_checkpoint, task_directory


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


def read_results(path):
    root = ElementTree.parse(path).getroot()
    if root.tag.rsplit("}", 1)[-1] not in {"testsuites", "testsuite"}:
        raise ValueError("expected a JUnit testsuite or testsuites report")
    results = {}
    for testcase in root.iter():
        if testcase.tag.rsplit("}", 1)[-1] != "testcase" or not testcase.get("name"):
            continue
        namespace = testcase.get("classname")
        key = f"{namespace}#{testcase.get('name')}" if namespace else testcase.get("name")
        children = {child.tag.rsplit("}", 1)[-1] for child in testcase}
        status = "failed" if {"failure", "error"} & children else "skipped" if "skipped" in children else "passed"
        results[key] = status if key not in results else "ambiguous"
    return results


def acceptance_results(mapping, scope, results):
    rows = {}
    for identifier, state in scope.items():
        tests = {selector: results.get(selector, "missing") for selector in mapping.get(identifier, [])}
        if state in {"deferred", "excluded", "pending"}:
            verdict = state
        elif "failed" in tests.values():
            verdict = "failed"
        elif tests and set(tests.values()) == {"passed"}:
            verdict = "passed"
        else:
            verdict = "unverified"
        rows[identifier] = {"status": verdict, "tests": tests}
    return rows


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--project", type=Path, required=True)
    cli.add_argument("--map", type=Path, required=True, help="JSON map from requirement IDs to JUnit selectors")
    cli.add_argument("--task", help="existing Framework intake task UUID")
    cli.add_argument("--requirement", action="append", default=[], help="limit this check to a specific requirement ID")
    cli.add_argument("command", nargs=argparse.REMAINDER, help="test command after --, with {junit} for the report path")
    args = cli.parse_args()
    command = args.command[1:] if args.command[:1] == ["--"] else args.command
    if not command or not any("{junit}" in argument for argument in command[1:]):
        cli.error("provide the project test command and its {junit} output argument after --")
    if not args.task and not args.requirement:
        cli.error("provide --task or the known --requirement IDs separately from the test map")
    receipt = {"status": "incomplete", "test_exit_code": None, "requirements": {}}
    try:
        mapping = json.loads(args.map.read_text(encoding="utf-8-sig"))
        if not isinstance(mapping, dict):
            raise ValueError("expected a JSON acceptance map")
        location = task_directory(args.project, args.task) if args.task else None
        intake = read_checkpoint(location) if location else None
        if intake:
            receipt["task"] = intake["task"]
            receipt["intake_revision"] = intake["revision"]
        scope = requirement_scope(intake, set(args.requirement), mapping)
        validate_mapping(mapping, scope)
        if not scope:
            raise ValueError("empty verification scope")
        with TemporaryDirectory(prefix="framework-acceptance-") as scratch:
            report = Path(scratch) / "acceptance.xml"
            invoked = [argument.replace("{junit}", str(report)) for argument in command]
            process = subprocess.run(invoked, cwd=args.project, stdout=sys.stderr, check=False)
            receipt["test_exit_code"] = process.returncode
            if report.is_file():
                results = read_results(report)
            else:
                results = {}
                receipt["diagnostic"] = "test command did not produce a JUnit report"
        rows = acceptance_results(mapping, scope, results)
        receipt["requirements"] = rows
        counts = {status: sum(row["status"] == status for row in rows.values())
                  for status in ("passed", "failed", "unverified", "pending", "deferred", "excluded")}
        receipt["confirmed"] = counts["passed"] + counts["failed"] + counts["unverified"]
        receipt["passed"] = counts["passed"]
        if location and read_checkpoint(location) != intake:
            receipt["diagnostic"] = "requirements changed while tests ran; rerun against the current revision"
        elif counts["passed"] and receipt["confirmed"] == counts["passed"] and not counts["pending"] and not process.returncode:
            receipt["status"] = "passed"
    except (OSError, ValueError, ElementTree.ParseError) as error:
        receipt["diagnostic"] = str(error)
    print(json.dumps(receipt, ensure_ascii=False))
    return 0 if receipt["status"] == "passed" else 1


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(main())
