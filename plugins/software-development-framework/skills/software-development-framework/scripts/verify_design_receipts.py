#!/usr/bin/env python3
"""Require passing receipts for the current design, review evidence and candidate bytes."""

import argparse
import hashlib
import json
from pathlib import Path
import sys

from design_intake import read_checkpoint, task_directory
from review_design_syntax import FORMATS


def digest(content):
    return hashlib.sha256(content).hexdigest()


def matches(receipt, expected):
    return (
        isinstance(receipt, dict) and receipt.get("verdict") == "pass"
        and isinstance(receipt.get("review_thread"), str) and bool(receipt["review_thread"])
        and receipt.get("sha256") == expected
    )


def validate_checkpoint(packet, checkpoint, complete):
    current = {item["id"]: item for item in checkpoint["items"]}
    reviewed = {item["id"]: item for item in packet["requirements"]}
    for identifier, item in reviewed.items():
        if current.get(identifier) != item:
            raise ValueError(f"{identifier}: reviewed requirement differs from the current checkpoint")
    if complete and (missing := current.keys() - reviewed.keys()):
        raise ValueError("missing checkpoint requirements: " + ", ".join(sorted(missing)))


def verify_design_evidence(raw, packet, logic, syntax, source, expected_checks, *, artifact=None):
    design = packet["design"].encode("utf-8")
    if not matches(logic, digest(raw)) or logic.get("design_sha256") != digest(design):
        raise ValueError("logic review does not pass for the current design and evidence")
    if expected_checks["require_tests"] and not logic.get("require_tests"):
        raise ValueError("logic receipt does not require an acceptance case for every confirmed requirement")
    candidate = packet["artifacts"][artifact].encode("utf-8") if artifact else design
    if source != candidate or not matches(syntax, digest(source)):
        raise ValueError("syntax review does not pass for the candidate in this logic review")
    if syntax.get("checks") != expected_checks:
        raise ValueError("syntax receipt does not cover the required format, dialect and checks")
    return digest(design)


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("packet", type=Path, help="exact JSON sent to the logic reviewer")
    cli.add_argument("logic_receipt", type=Path)
    cli.add_argument("syntax_receipt", type=Path)
    cli.add_argument("file", help="exact candidate or - for standard input")
    cli.add_argument("--artifact", help="key in the reviewed packet's artifacts for a separate skeleton")
    cli.add_argument("--project", type=Path, help="project root for the current intake checkpoint")
    cli.add_argument("--task", help="intake task UUID")
    cli.add_argument("--format", choices=FORMATS, default="markdown")
    cli.add_argument("--dialect")
    cli.add_argument("--require-tests", action="store_true")
    cli.add_argument("--require-behavior", action="store_true")
    cli.add_argument("--scope", choices=("section", "complete"), default="complete")
    args = cli.parse_args()
    if (args.project is None) != (args.task is None):
        cli.error("--project and --task must be supplied together")
    if args.scope == "section" and args.task is None:
        cli.error("section verification needs --project and --task")
    try:
        raw = args.packet.read_bytes()
        packet = json.loads(raw.decode("utf-8-sig"))
        logic = json.loads(args.logic_receipt.read_bytes())
        syntax = json.loads(args.syntax_receipt.read_bytes())
        if args.task is not None:
            checkpoint = read_checkpoint(task_directory(args.project, args.task))
            validate_checkpoint(packet, checkpoint, args.scope == "complete")
        source = sys.stdin.buffer.read() if args.file == "-" else Path(args.file).read_bytes()
        expected_checks = {
            "format": args.format,
            "dialect": args.dialect.lower() if args.dialect else None,
            "require_tests": args.require_tests,
            "require_behavior": args.require_behavior,
        }
        verify_design_evidence(raw, packet, logic, syntax, source, expected_checks, artifact=args.artifact)
    except (OSError, ValueError, KeyError, TypeError, AttributeError) as error:
        print(str(error), file=sys.stderr)
        return 1
    print("Current candidate and review evidence match both passing receipts.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
