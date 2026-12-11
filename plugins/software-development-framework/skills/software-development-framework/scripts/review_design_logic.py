#!/usr/bin/env python3
"""Review confirmed requirements, behavior and acceptance in an independent session."""

import argparse
import hashlib
import json
from pathlib import Path
import re
import subprocess
import sys

from check_design_syntax import markdown_parts, validate_markdown, validate_pseudocode
from review_design_syntax import run_reviewer, validated_verdict
from verify_design_receipts import approved_test_snapshot


PROFILE = Path(__file__).resolve().parents[1] / "agents" / "logic-compliance-reviewer.toml"
HEADING = re.compile(r"^ {0,3}#{1,6}\s+(.+)$")


def nonempty(value):
    return isinstance(value, str) and bool(value.strip())


def contains_identifier(text, identifier):
    return re.search(rf"(?<![\w.-]){re.escape(identifier)}(?![\w.-])", text) is not None


def design_index(design):
    sections = []
    tests = set()
    for start, info, content in markdown_parts(design):
        if info is None:
            if heading := HEADING.match(content):
                sections.append((heading[1], [content]))
            elif sections:
                sections[-1][1].append(content)
        elif info and info[0].lower() == "pseudocode":
            try:
                cases, _ = validate_pseudocode(content)
            except SyntaxError as error:
                raise SyntaxError(error.msg, ("", start + (error.lineno or 1), 1, "")) from error
            tests.update(cases)
    return sections, tests


def validate_candidate(candidate, *, require_tests=False):
    if not isinstance(candidate, dict) or not nonempty(candidate.get("design")):
        raise ValueError("provide a nonempty design string")
    requirements = candidate.get("requirements")
    coverage = candidate.get("coverage")
    evidence = candidate.get("evidence")
    if not isinstance(requirements, list) or not requirements or not isinstance(coverage, dict):
        raise ValueError("provide requirements and the coverage map")
    if not isinstance(evidence, list) or any(
        not isinstance(entry, dict) or not all(nonempty(entry.get(key)) for key in ("source", "text"))
        for entry in evidence
    ):
        raise ValueError("evidence must list source and text for each excerpt")

    artifacts = candidate.get("artifacts", {})
    if not isinstance(artifacts, dict) or any(
        not nonempty(key) or not nonempty(content) for key, content in artifacts.items()
    ):
        raise ValueError("artifacts must map skeleton identifiers to their exact text")
    approved_test_snapshot(candidate)

    design = candidate["design"]
    sections, known_tests = design_index(design)
    seen = set()
    errors = []
    for requirement in requirements:
        if not isinstance(requirement, dict) or not all(
            nonempty(requirement.get(key)) for key in ("id", "source", "text", "status")
        ):
            raise ValueError("requirements need id, source, text and status")
        identifier, status = requirement["id"], requirement["status"]
        if identifier in seen:
            raise ValueError(f"duplicate requirement {identifier}")
        seen.add(identifier)
        if status not in {"confirmed", "pending", "excluded", "deferred"}:
            raise ValueError(f"invalid status for {identifier}")
        if status == "pending":
            errors.append(f"{identifier}: unresolved requirement affecting this review")
        if status != "confirmed":
            continue
        links = coverage.get(identifier)
        if not isinstance(links, dict) or not nonempty(links.get("section")):
            errors.append(f"{identifier}: missing design section")
            continue
        section = links["section"]
        matches = [lines for title, lines in sections if contains_identifier(title, section)]
        if len(matches) != 1:
            errors.append(f"{identifier}: expected one design heading for {section}")
        elif not any(contains_identifier(line, identifier) for line in matches[0]):
            errors.append(f"{identifier}: requirement is missing from section {section}")
        cases = links.get("tests")
        if not isinstance(cases, list) or any(not nonempty(case) for case in cases):
            errors.append(f"{identifier}: acceptance map must list case IDs")
        elif cases:
            for case in cases:
                if case not in known_tests:
                    errors.append(f"{identifier}: acceptance case {case} is missing from the candidate")
        elif require_tests:
            errors.append(f"{identifier}: detailed design requires an acceptance case")
        elif not nonempty(links.get("verification")) or links["verification"] not in design:
            errors.append(f"{identifier}: missing acceptance case or explicit review criterion")
    for identifier in coverage.keys() - seen:
        errors.append(f"{identifier}: coverage refers to an unknown requirement")
    return errors


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--check-coverage", action="store_true", help="check requirement links without starting the reviewer")
    cli.add_argument("--require-tests", action="store_true", help="require a pseudocode case for every confirmed requirement")
    cli.add_argument("--require-behavior", action="store_true", help="also run the full Markdown syntax check on the detailed design")
    cli.add_argument("file", help="JSON packet with design, requirements, coverage and evidence, or - for standard input")
    args = cli.parse_args()
    if args.require_behavior and not args.check_coverage:
        cli.error("--require-behavior applies to the combined static check with --check-coverage")
    receipt = {"require_tests": args.require_tests, "verdict": "blocked", "sha256": None, "design_sha256": None, "review_thread": None, "diagnostics": []}
    try:
        raw = sys.stdin.buffer.read() if args.file == "-" else Path(args.file).read_bytes()
        receipt["sha256"] = hashlib.sha256(raw).hexdigest()
        candidate = json.loads(raw.decode("utf-8-sig"))
        errors = validate_candidate(candidate, require_tests=args.require_tests)
        if args.require_behavior and not errors:
            validate_markdown(candidate["design"], require_tests=args.require_tests, require_behavior=True)
        receipt["design_sha256"] = hashlib.sha256(candidate["design"].encode("utf-8")).hexdigest()
        if errors:
            receipt["verdict"] = "fail"
            receipt["diagnostics"] = [{"line": 0, "message": error} for error in errors]
        elif args.check_coverage:
            receipt["verdict"] = "coverage-only"
        else:
            receipt["review_thread"], result = run_reviewer(candidate, profile=PROFILE)
            receipt["verdict"] = validated_verdict(result)
            receipt["diagnostics"] = result["diagnostics"]
    except SyntaxError as error:
        receipt["verdict"] = "fail"
        receipt["diagnostics"] = [{"line": error.lineno or 0, "message": error.msg}]
    except json.JSONDecodeError as error:
        receipt["diagnostics"] = [{"line": error.lineno, "message": (
            "Expected a JSON review packet with design, requirements, coverage and evidence. "
            "For raw Markdown use check_design_syntax.py. " + error.msg
        )}]
    except (OSError, ValueError, KeyError, TypeError, subprocess.TimeoutExpired) as error:
        receipt["diagnostics"] = [{"line": 0, "message": str(error)}]
    print(json.dumps(receipt, ensure_ascii=False))
    return {"pass": 0, "coverage-only": 0, "fail": 1, "blocked": 2}[receipt["verdict"]]


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(main())
