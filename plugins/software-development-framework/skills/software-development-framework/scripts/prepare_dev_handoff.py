#!/usr/bin/env python3
"""Seal the reviewed design sent from a design agent to a different development agent."""

import argparse
import json
from pathlib import Path
import sys

from design_intake import read_checkpoint, task_directory
from verify_design_receipts import (
    approved_test_snapshot, digest, validate_checkpoint, verify_artifact_receipts, verify_design_evidence,
)


DETAIL_CHECKS = {"format": "markdown", "dialect": None, "require_tests": True, "require_behavior": True}


def read_json(path):
    return json.loads(path.read_bytes().decode("utf-8-sig"))


def seal(args):
    raw = args.packet.read_bytes()
    packet = json.loads(raw.decode("utf-8-sig"))
    syntax, logic = read_json(args.syntax), read_json(args.logic)
    artifacts = read_json(args.artifact_receipts) if args.artifact_receipts else None
    design_sha = verify_design_evidence(raw, packet, logic, syntax, args.design.read_bytes(), DETAIL_CHECKS,
                                        artifact_receipts=artifacts, author=args.designer)
    if not args.designer.strip() or not args.authorization_reference.strip():
        raise ValueError("record the designer and the project's development authorization reference")
    if len({args.designer, syntax["review_thread"], logic["review_thread"]}) != 3:
        raise ValueError("design and its reviews need separate agent sessions")
    if args.task:
        checkpoint = read_checkpoint(task_directory(args.project, args.task))
        validate_checkpoint(packet, checkpoint, complete=True)
    handoff = {
        "task": args.task,
        "designer": args.designer,
        "authorization_reference": args.authorization_reference,
        "design_sha256": design_sha,
        "packet_sha256": digest(raw),
        "reviewed_packet": raw.decode("utf-8"),
    }
    if artifacts:
        handoff["artifact_receipts"] = artifacts
    return handoff


def load_handoff(path, expected, developer):
    handoff_raw = path.read_bytes()
    handoff = json.loads(handoff_raw.decode("utf-8-sig"))
    if digest(handoff_raw) != expected:
        raise ValueError("handoff does not match the coordinator's fingerprint")
    if not developer.strip() or developer == handoff["designer"]:
        raise ValueError("development needs a different agent session from design")
    raw = handoff["reviewed_packet"].encode("utf-8")
    packet = json.loads(raw.decode("utf-8-sig"))
    if digest(raw) != handoff["packet_sha256"] or digest(packet["design"].encode("utf-8")) != handoff["design_sha256"]:
        raise ValueError("reviewed design does not match the handoff")
    verify_artifact_receipts(packet, handoff.get("artifact_receipts"), author=handoff["designer"])
    return handoff, raw, packet


def verify(args):
    handoff, _, packet = load_handoff(args.handoff, args.expected, args.developer)
    approved_test_snapshot(packet)
    task = handoff.get("task")
    if task and args.task and args.task != task:
        raise ValueError("task does not match the sealed handoff")
    task = task or args.task
    if task:
        if args.project is None:
            raise ValueError("provide --project for the sealed handoff's intake task")
        checkpoint = read_checkpoint(task_directory(args.project, task))
        validate_checkpoint(packet, checkpoint, complete=True)
    return {"designer": handoff["designer"], "developer": args.developer,
                    "design_sha256": handoff["design_sha256"], "verdict": "ready"}


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--project", type=Path)
    cli.add_argument("--task", help="intake task, if any")
    actions = cli.add_subparsers(dest="action", required=True)
    create = actions.add_parser("seal")
    create.add_argument("design", type=Path)
    create.add_argument("packet", type=Path)
    create.add_argument("syntax", type=Path)
    create.add_argument("logic", type=Path)
    create.add_argument("--designer", required=True, help="actual design agent session or thread ID")
    create.add_argument("--authorization-reference", required=True, help="reference to approval or authorized combined request")
    create.add_argument("--artifact-receipts", type=Path, help="JSON map from external skeleton IDs to their syntax receipts")
    check = actions.add_parser("verify")
    check.add_argument("handoff", type=Path)
    check.add_argument("--expected", required=True, help="SHA-256 of the sealed handoff supplied by the coordinator")
    check.add_argument("--developer", required=True, help="actual development agent session or thread ID")
    args = cli.parse_args()
    if args.action == "seal" and (args.project is None) != (args.task is None):
        cli.error("--project and --task must be supplied together when sealing")
    try:
        handoff = seal(args) if args.action == "seal" else verify(args)
    except (OSError, ValueError, KeyError, TypeError, AttributeError) as error:
        print(str(error), file=sys.stderr)
        return 1
    print(json.dumps(handoff, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(main())
