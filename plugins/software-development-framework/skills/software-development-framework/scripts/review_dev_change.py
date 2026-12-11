#!/usr/bin/env python3
"""Run independent requirements and code reviews on the same implementation evidence."""

import argparse
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
from pathlib import Path
import subprocess
import sys

from design_intake import read_checkpoint, task_directory
from dev_snapshot import check_approved_tests, check_snapshot, tracked_change
from prepare_dev_handoff import load_handoff
from review_design_syntax import run_reviewer, validated_verdict
from verify_design_receipts import approved_test_snapshot, digest


AGENTS = Path(__file__).resolve().parents[1] / "agents"
ROLES = {
    "requirements": AGENTS / "dev-requirements-reviewer.toml",
    "code": AGENTS / "dev-code-reviewer.toml",
}


def validate_changes(packet):
    if not isinstance(packet, dict) or not isinstance(packet.get("diff"), str):
        raise ValueError("provide the exact diff; use an empty string for verified existing behavior")
    requirements = packet.get("requirements")
    acceptance = packet.get("acceptance")
    evidence = packet.get("evidence")
    if not isinstance(requirements, list) or not requirements or not isinstance(acceptance, dict):
        raise ValueError("provide confirmed requirements and acceptance results")
    if not isinstance(evidence, list) or not evidence or any(
        not isinstance(entry, dict) or not all(isinstance(entry.get(key), str) and entry[key].strip()
                                               for key in ("source", "text"))
        for entry in evidence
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
        if not isinstance(requirement, dict) or not all(
            isinstance(requirement.get(key), str) and requirement[key].strip()
            for key in ("id", "source", "text")
        ):
            raise ValueError("each requirement needs a stable id, source and text")
        identifier = requirement["id"]
        if identifier in required:
            raise ValueError(f"duplicate requirement {identifier}")
        required.add(identifier)
        row = observations.get(identifier, {})
        if not isinstance(row, dict) or row.get("status") != "passed":
            problems.append(f"{identifier}: acceptance is missing or did not pass")
        elif "tests" in row:
            tests = row["tests"]
            if not isinstance(tests, dict) or not tests or any(result != "passed" for result in tests.values()):
                problems.append(f"{identifier}: some acceptance tests are missing or did not pass")
        elif not isinstance(row.get("evidence"), str) or not row["evidence"].strip():
            problems.append(f"{identifier}: passed acceptance needs test or observation evidence")
        if design_sha and isinstance(row, dict) and "tests" in row:
            cases = row.get("cases")
            if not isinstance(cases, dict) or not cases or any(
                not isinstance(results, dict) or not results
                or any(result != "passed" for result in results.values()) for results in cases.values()
            ):
                problems.append(f"{identifier}: approved acceptance case evidence is incomplete")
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
                verified = isinstance(observed, str) and observed.strip()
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
        thread, result = run_reviewer(packet, profile=profile)
        return {"verdict": validated_verdict(result), "review_thread": thread, "diagnostics": result["diagnostics"]}
    except (OSError, ValueError, KeyError, TypeError, subprocess.TimeoutExpired) as error:
        return {"verdict": "blocked", "review_thread": None,
                "diagnostics": [{"line": 0, "message": str(error)}]}


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--project", type=Path, help="workspace for checking current acceptance file hashes and requirements")
    cli.add_argument("--base", help="review the actual Git diff of acceptance snapshot files against this task starting commit")
    cli.add_argument("--handoff", type=Path, help="the same approved handoff used for acceptance")
    cli.add_argument("--handoff-sha256", help="handoff fingerprint supplied by the coordinator")
    cli.add_argument("--developer", help="development agent thread ID for --handoff")
    cli.add_argument("file", help="exact JSON review packet or - for standard input")
    args = cli.parse_args()
    if args.handoff:
        if not args.handoff_sha256 or not args.developer:
            cli.error("--handoff requires --handoff-sha256 and --developer")
    elif args.handoff_sha256 or args.developer:
        cli.error("--handoff-sha256 and --developer require --handoff")
    receipt = {"verdict": "blocked", "sha256": None, "diff_sha256": None, "reviews": {}, "diagnostics": []}
    try:
        raw = sys.stdin.buffer.read() if args.file == "-" else Path(args.file).read_bytes()
        receipt["sha256"] = hashlib.sha256(raw).hexdigest()
        packet = json.loads(raw.decode("utf-8-sig"))
        if args.base and isinstance(packet, dict):
            packet = {**packet, "diff": ""}
        problems = validate_changes(packet)
        receipt["diff_sha256"] = hashlib.sha256(packet["diff"].encode()).hexdigest()
        if problems:
            receipt["verdict"] = "fail"
            receipt["diagnostics"] = problems
        else:
            check_current_evidence(args, packet)
            if args.base:
                if args.project is None or not packet["acceptance"].get("snapshot"):
                    raise ValueError("--base needs --project and an acceptance snapshot")
                receipt["base_revision"], packet["diff"] = tracked_change(
                    args.project, args.base, packet["acceptance"]["snapshot"]
                )
                receipt["diff_sha256"] = digest(packet["diff"].encode("utf-8"))
            keys = ("requirements", "diff", "acceptance", "evidence", "design_sha256", "design_revision")
            evidence_packet = {key: packet[key] for key in keys if key in packet}
            with ThreadPoolExecutor(max_workers=len(ROLES)) as pool:
                jobs = {role: pool.submit(review_role, evidence_packet, profile) for role, profile in ROLES.items()}
                receipt["reviews"] = {role: job.result() for role, job in jobs.items()}
            results = {result["verdict"] for result in receipt["reviews"].values()}
            threads = [result["review_thread"] for result in receipt["reviews"].values()]
            if "fail" in results:
                receipt["verdict"] = "fail"
            elif results == {"pass"} and all(threads) and len(set(threads)) == len(ROLES):
                check_current_evidence(args, packet)
                if args.base:
                    _, current_diff = tracked_change(args.project, receipt["base_revision"], packet["acceptance"]["snapshot"])
                    if digest(current_diff.encode("utf-8")) != receipt["diff_sha256"]:
                        raise ValueError("reviewed Git change differs from the current workspace")
                receipt["verdict"] = "pass"
            elif results == {"pass"}:
                receipt["diagnostics"] = ["independent reviews must have different session IDs"]
    except (OSError, ValueError, KeyError, TypeError, AttributeError) as error:
        receipt["diagnostics"] = [str(error)]
    print(json.dumps(receipt, ensure_ascii=False))
    return {"pass": 0, "fail": 1, "blocked": 2}[receipt["verdict"]]


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(main())
