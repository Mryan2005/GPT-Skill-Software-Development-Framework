#!/usr/bin/env python3
"""Run independent requirements and code reviews on the same implementation evidence."""

import argparse
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import subprocess
import sys

from design_intake import read_checkpoint, task_directory
from dev_handoff import add_handoff_options, check_handoff_options, load_handoff
from dev_snapshot import approved_test_snapshot, check_approved_tests, check_snapshot, tracked_change
from review_io import digest, emit_verdict, has_text_fields, nonempty, read_source
from review_session import AGENTS, run_reviewer


ROLES = {
    "requirements": AGENTS / "dev-requirements-reviewer.toml",
    "code": AGENTS / "dev-code-reviewer.toml",
}


def all_passed(results):
    return isinstance(results, dict) and bool(results) and all(state == "passed" for state in results.values())


def observation_errors(identifier, row, design_sha):
    if not isinstance(row, dict) or row.get("status") != "passed":
        yield f"{identifier}: acceptance is missing or did not pass"
    elif "tests" in row:
        if not all_passed(row["tests"]):
            yield f"{identifier}: some acceptance tests are missing or did not pass"
    elif not nonempty(row.get("evidence")):
        yield f"{identifier}: passed acceptance needs test or observation evidence"
    if design_sha and isinstance(row, dict) and "tests" in row:
        cases = row.get("cases")
        if not isinstance(cases, dict) or not cases or not all(map(all_passed, cases.values())):
            yield f"{identifier}: approved acceptance case evidence is incomplete"


def validate_changes(packet):
    if not isinstance(packet, dict) or not isinstance(packet.get("diff"), str):
        raise ValueError("provide the exact diff; use an empty string for verified existing behavior")
    requirements = packet.get("requirements")
    acceptance = packet.get("acceptance")
    evidence = packet.get("evidence")
    if not isinstance(requirements, list) or not requirements or not isinstance(acceptance, dict):
        raise ValueError("provide confirmed requirements and acceptance results")
    if not isinstance(evidence, list) or not evidence or any(
        not has_text_fields(entry, "source", "text") for entry in evidence
    ):
        raise ValueError("evidence must contain reproducible source and text excerpts")
    observations = acceptance.get("requirements")
    if not isinstance(observations, dict):
        raise ValueError("acceptance results need a map of requirement IDs to observations")

    problems = []
    if acceptance.get("status") != "passed" or acceptance.get("test_exit_code", 0) != 0:
        problems.append("the implementation acceptance run is incomplete")
    design_sha = packet.get("design_sha256")
    if design_sha is not None and (not isinstance(design_sha, str) or not design_sha
                                   or acceptance.get("design_sha256") != design_sha):
        problems.append("acceptance evidence must come from the approved design packet")
    required = set()
    for requirement in requirements:
        if not has_text_fields(requirement, "id", "source", "text"):
            raise ValueError("each requirement needs a stable id, source and text")
        identifier = requirement["id"]
        if identifier in required:
            raise ValueError(f"duplicate requirement {identifier}")
        required.add(identifier)
        problems.extend(observation_errors(identifier, observations.get(identifier), design_sha))
    extra = {identifier for identifier, row in observations.items()
             if isinstance(row, dict) and row.get("status") not in {"excluded", "deferred"}} - required
    if extra:
        problems.append("review packet omits acceptance requirement IDs: " + ", ".join(sorted(extra)))
    return problems


def check_requirement_text(supplied, authoritative, label):
    approved_by_id = {row["id"]: row for row in authoritative if row.get("status") == "confirmed"}
    for requirement in supplied:
        identifier = requirement["id"]
        approved = approved_by_id.get(identifier)
        if not approved or any(requirement[key] != approved[key] for key in ("source", "text")):
            raise ValueError(f"{identifier}: review requirement differs from the {label}")


def check_handoff_evidence(args, packet):
    acceptance = packet["acceptance"]
    if not args.handoff:
        if acceptance.get("handoff_sha256"):
            raise ValueError("provide the approved handoff when reviewing a handoff acceptance run")
        return
    handoff, raw, approved = load_handoff(args.handoff, args.handoff_sha256, args.developer)
    if (acceptance.get("handoff_sha256") != args.handoff_sha256
            or acceptance.get("design_sha256") != digest(raw)
            or (handoff.get("task") and acceptance.get("task") != handoff["task"])):
        raise ValueError("acceptance evidence must come from this approved handoff and intake task")
    check_approved_tests(approved_test_snapshot(approved), acceptance.get("snapshot"))
    check_requirement_text(packet["requirements"], approved["requirements"], "approved handoff")
    for requirement in packet["requirements"]:
        identifier = requirement["id"]
        approved_cases = approved["coverage"][identifier]["tests"]
        row = acceptance["requirements"][identifier]
        cases = row.get("cases")
        if not isinstance(cases, dict):
            raise ValueError(f"{identifier}: invalid approved case evidence")
        for case in approved_cases:
            observed = cases.get(case)
            if "tests" in row:
                verified = isinstance(observed, dict) and observed and all(
                    state == "passed" and row["tests"].get(selector) == "passed"
                    for selector, state in observed.items()
                )
            else:
                verified = nonempty(observed)
            if not verified:
                raise ValueError(f"{identifier}: approved acceptance case is missing valid evidence: {case}")


def check_current_evidence(args, packet):
    acceptance = packet["acceptance"]
    project = args.project
    if ("snapshot" in acceptance or "task" in acceptance) and project is None:
        raise ValueError("provide --project to verify the current acceptance evidence")
    if "snapshot" in acceptance:
        check_snapshot(project, acceptance["snapshot"])
    elif any("tests" in row for row in acceptance["requirements"].values() if isinstance(row, dict)):
        raise ValueError("rerun acceptance with --snapshot before reviewing this project")
    check_handoff_evidence(args, packet)
    if "task" in acceptance:
        checkpoint = read_checkpoint(task_directory(project, acceptance["task"]))
        if checkpoint["revision"] != acceptance.get("intake_revision"):
            raise ValueError("requirements changed after the acceptance run")
        check_requirement_text(packet["requirements"], checkpoint["items"], "current intake")


def review_role(packet, profile):
    try:
        return run_reviewer(packet, profile=profile)
    except (OSError, ValueError, KeyError, TypeError, subprocess.TimeoutExpired) as error:
        return {"verdict": "blocked", "review_thread": None,
                "diagnostics": [{"line": 0, "message": str(error)}]}


def review_changes(args, packet, receipt):
    check_current_evidence(args, packet)
    if args.base:
        if args.project is None or not packet["acceptance"].get("snapshot"):
            raise ValueError("--base needs --project and an acceptance snapshot")
        receipt["base_revision"], packet["diff"] = tracked_change(
            args.project, args.base, packet["acceptance"]["snapshot"]
        )
        receipt["diff_sha256"] = digest(packet["diff"].encode("utf-8"))

    keys = ("requirements", "diff", "acceptance", "evidence", "design_sha256", "design_revision")
    evidence = {key: packet[key] for key in keys if key in packet}
    with ThreadPoolExecutor(max_workers=len(ROLES)) as pool:
        jobs = {role: pool.submit(review_role, evidence, profile) for role, profile in ROLES.items()}
        receipt["reviews"] = {role: job.result() for role, job in jobs.items()}

    results = {result["verdict"] for result in receipt["reviews"].values()}
    if "fail" in results:
        receipt["verdict"] = "fail"
        return
    if results != {"pass"}:
        return
    threads = {result["review_thread"] for result in receipt["reviews"].values()}
    if not all(threads) or len(threads) != len(ROLES):
        receipt["diagnostics"] = ["independent reviews must have different session IDs"]
        return

    # The worktree and requirement revision can change while either reviewer runs.
    check_current_evidence(args, packet)
    if args.base:
        _, current_diff = tracked_change(args.project, receipt["base_revision"], packet["acceptance"]["snapshot"])
        if digest(current_diff.encode("utf-8")) != receipt["diff_sha256"]:
            raise ValueError("reviewed Git change differs from the current workspace")
    receipt["verdict"] = "pass"


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--project", type=Path, help="workspace for checking current acceptance file hashes and requirements")
    cli.add_argument("--base", help="review the actual Git diff of acceptance snapshot files against this task starting commit")
    add_handoff_options(cli)
    cli.add_argument("file", help="exact JSON review packet or - for standard input")
    args = cli.parse_args()
    check_handoff_options(cli, args)
    receipt = {"verdict": "blocked", "sha256": None, "diff_sha256": None, "reviews": {}, "diagnostics": []}
    try:
        raw = read_source(args.file)
        receipt["sha256"] = digest(raw)
        packet = json.loads(raw.decode("utf-8-sig"))
        if args.base and isinstance(packet, dict):
            packet = {**packet, "diff": ""}
        problems = validate_changes(packet)
        receipt["diff_sha256"] = digest(packet["diff"].encode())
        if problems:
            receipt["verdict"] = "fail"
            receipt["diagnostics"] = problems
        else:
            review_changes(args, packet, receipt)
    except (OSError, ValueError, KeyError, TypeError, AttributeError) as error:
        receipt["diagnostics"] = [str(error)]
    return emit_verdict(receipt)


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(main())
