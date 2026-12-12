#!/usr/bin/env python3
"""Review confirmed requirements, behavior and acceptance in an independent session."""

import argparse
import json
import re
import subprocess
import sys

from design_intake import STATUSES
from design_markdown import design_index, design_parts, validate_markdown
from dev_snapshot import approved_test_snapshot
from review_io import digest, emit_verdict, has_text_fields, nonempty, read_source
from review_session import AGENTS, run_reviewer


PROFILE = AGENTS / "logic-compliance-reviewer.toml"


def contains_identifier(text, identifier):
    return re.search(rf"(?<![\w.-]){re.escape(identifier)}(?![\w.-])", text) is not None


def validate_candidate(candidate, *, require_tests=False, require_behavior=False):
    if not isinstance(candidate, dict) or not nonempty(candidate.get("design")):
        raise ValueError("provide a nonempty design string")
    requirements = candidate.get("requirements")
    coverage = candidate.get("coverage")
    evidence = candidate.get("evidence")
    if not isinstance(requirements, list) or not requirements or not isinstance(coverage, dict):
        raise ValueError("provide requirements and the coverage map")
    if not isinstance(evidence, list) or any(
        not has_text_fields(entry, "source", "text")
        for entry in evidence
    ):
        raise ValueError("evidence must list source and text for each excerpt")

    artifacts = candidate.get("artifacts", {})
    if not isinstance(artifacts, dict) or any(
        not nonempty(key) or not nonempty(content) for key, content in artifacts.items()
    ):
        raise ValueError("artifacts must map skeleton identifiers to their exact text")
    approved_test_snapshot(candidate)

    # Report missing links with their requirement IDs before general syntax errors.
    parts = list(design_parts(candidate["design"]))
    errors = coverage_errors(candidate, parts, require_tests)
    if require_behavior and not errors:
        validate_markdown(parts, require_tests=require_tests, require_behavior=True)
    return errors


def coverage_errors(candidate, parts, require_tests):
    sections, known_tests = design_index(parts)
    coverage = candidate["coverage"]
    seen = set()
    errors = []
    for requirement in candidate["requirements"]:
        if not has_text_fields(requirement, "id", "source", "text", "status"):
            raise ValueError("requirements need id, source, text and status")
        identifier, status = requirement["id"], requirement["status"]
        if identifier in seen:
            raise ValueError(f"duplicate requirement {identifier}")
        seen.add(identifier)
        if status not in STATUSES:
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
        elif not nonempty(links.get("verification")) or links["verification"] not in candidate["design"]:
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
    receipt = {
        "require_tests": args.require_tests, "verdict": "blocked", "sha256": None,
        "design_sha256": None, "review_thread": None, "diagnostics": [],
    }
    try:
        raw = read_source(args.file)
        receipt["sha256"] = digest(raw)
        candidate = json.loads(raw.decode("utf-8-sig"))
        errors = validate_candidate(candidate, require_tests=args.require_tests, require_behavior=args.require_behavior)
        receipt["design_sha256"] = digest(candidate["design"].encode("utf-8"))
        if errors:
            receipt["verdict"] = "fail"
            receipt["diagnostics"] = [{"line": 0, "message": error} for error in errors]
        elif args.check_coverage:
            receipt["verdict"] = "coverage-only"
        else:
            receipt.update(run_reviewer(candidate, profile=PROFILE))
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
    return emit_verdict(receipt)


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(main())
