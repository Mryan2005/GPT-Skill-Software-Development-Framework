#!/usr/bin/env python3
"""Require passing receipts for the current design, review evidence and candidate bytes."""

import argparse
import hashlib
import json
from pathlib import Path
import sys

from design_intake import read_checkpoint, task_directory
from dev_snapshot import project_relative_file
from review_design_syntax import FORMATS


ARTIFACT_FORMATS = set(FORMATS) - {"markdown"}
SOURCE_SUFFIXES = {".py": "python", ".pyi": "python", ".sql": "sql"}
NATIVE_CHECKS = {"format": "native", "dialect": None, "require_tests": False, "require_behavior": False}


def digest(content):
    return hashlib.sha256(content).hexdigest()


def approved_test_snapshot(packet):
    sources = packet.get("acceptance_sources", {})
    artifacts = packet.get("artifacts", {})
    if not isinstance(sources, dict):
        raise ValueError("acceptance_sources must map project-relative test paths to reviewed artifact IDs")
    snapshot = {}
    for name, identifier in sources.items():
        if project_relative_file(name).as_posix() != name:
            raise ValueError(f"use a normalized project-relative acceptance path: {name}")
        if not isinstance(identifier, str) or not isinstance(artifacts, dict) or identifier not in artifacts:
            raise ValueError(f"{name}: acceptance source needs an existing reviewed artifact ID")
        content = artifacts[identifier]
        if not isinstance(content, str) or not content.strip():
            raise ValueError(f"{name}: reviewed acceptance source must contain the file text")
        snapshot[name] = digest(content.encode("utf-8"))
    return snapshot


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


def verify_artifact_receipts(packet, receipts=None, *, author=None, logic_reviewer=None):
    artifacts = packet.get("artifacts", {})
    receipts = {} if receipts is None else receipts
    if not isinstance(artifacts, dict) or not isinstance(receipts, dict):
        raise ValueError("artifacts and artifact receipts must be keyed by the skeleton identifier")
    if missing := artifacts.keys() - receipts.keys():
        raise ValueError("missing syntax receipts for artifacts: " + ", ".join(sorted(missing)))
    if extra := receipts.keys() - artifacts.keys():
        raise ValueError("syntax receipts without reviewed artifacts: " + ", ".join(sorted(extra)))
    for name, content in artifacts.items():
        receipt = receipts[name]
        if (not isinstance(receipt, dict) or receipt.get("verdict") != "pass"
                or receipt.get("sha256") != digest(content.encode("utf-8"))):
            raise ValueError(f"{name}: syntax receipt does not pass for the reviewed skeleton bytes")
        if receipt.get("kind") == "native":
            command = receipt.get("command")
            if (type(receipt.get("exit_code")) is not int or receipt["exit_code"] != 0
                    or not isinstance(command, list) or not all(isinstance(arg, str) and arg for arg in command)
                    or not any("{source}" in arg for arg in command[1:])):
                raise ValueError(f"{name}: native syntax receipt needs a successful check against the source")
            continue
        checks = receipt.get("checks")
        expected = SOURCE_SUFFIXES.get(Path(name).suffix.lower())
        if (not isinstance(checks, dict) or checks.get("format") not in ARTIFACT_FORMATS
                or (expected and checks["format"] != expected)
                or not matches(receipt, receipt["sha256"])):
            raise ValueError(f"{name}: syntax receipt must cover the skeleton's source format")
        if receipt["review_thread"] in {author, logic_reviewer}:
            raise ValueError(f"{name}: syntax review needs a separate session from design and logic review")


def verify_design_evidence(raw, packet, logic, syntax, source, expected_checks, *, artifact=None,
                           artifact_receipts=None, author=None):
    design = packet["design"].encode("utf-8")
    if not matches(logic, digest(raw)) or logic.get("design_sha256") != digest(design):
        raise ValueError("logic review does not pass for the current design and evidence")
    if expected_checks["require_tests"] and not logic.get("require_tests"):
        raise ValueError("logic receipt does not require an acceptance case for every confirmed requirement")
    approved_test_snapshot(packet)
    if artifact:
        content = packet["artifacts"][artifact]
        verify_artifact_receipts({"artifacts": {artifact: content}}, {artifact: syntax},
                                 author=author, logic_reviewer=logic["review_thread"])
        candidate = content.encode("utf-8")
    else:
        verify_artifact_receipts(packet, artifact_receipts, author=author, logic_reviewer=logic["review_thread"])
        candidate = design
    native = artifact and syntax.get("kind") == "native"
    if source != candidate or (not native and not matches(syntax, digest(source))):
        raise ValueError("syntax review does not pass for the candidate in this logic review")
    actual_checks = NATIVE_CHECKS if native else syntax.get("checks")
    if actual_checks != expected_checks:
        raise ValueError("syntax receipt does not cover the required format, dialect and checks")
    return digest(design)


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("packet", type=Path, help="exact JSON sent to the logic reviewer")
    cli.add_argument("logic_receipt", type=Path)
    cli.add_argument("syntax_receipt", type=Path)
    cli.add_argument("file", help="exact candidate or - for standard input")
    cli.add_argument("--artifact", help="key in the reviewed packet's artifacts for a separate skeleton")
    cli.add_argument("--artifact-receipts", type=Path, help="JSON map from external skeleton IDs to their syntax receipts")
    cli.add_argument("--project", type=Path, help="project root for the current intake checkpoint")
    cli.add_argument("--task", help="intake task UUID")
    cli.add_argument("--format", choices=(*FORMATS, "native"), default="markdown")
    cli.add_argument("--dialect")
    cli.add_argument("--require-tests", action="store_true")
    cli.add_argument("--require-behavior", action="store_true")
    cli.add_argument("--scope", choices=("section", "complete"), default="complete")
    args = cli.parse_args()
    if (args.project is None) != (args.task is None):
        cli.error("--project and --task must be supplied together")
    if args.scope == "section" and args.task is None:
        cli.error("section verification needs --project and --task")
    if args.artifact and args.artifact_receipts:
        cli.error("--artifact checks one skeleton using the positional syntax receipt")
    if args.format == "native" and not args.artifact:
        cli.error("--format native requires --artifact")
    try:
        raw = args.packet.read_bytes()
        packet = json.loads(raw.decode("utf-8-sig"))
        logic = json.loads(args.logic_receipt.read_bytes())
        syntax = json.loads(args.syntax_receipt.read_bytes())
        artifact_receipts = json.loads(args.artifact_receipts.read_bytes()) if args.artifact_receipts else None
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
        verify_design_evidence(raw, packet, logic, syntax, source, expected_checks, artifact=args.artifact,
                               artifact_receipts=artifact_receipts)
    except (OSError, ValueError, KeyError, TypeError, AttributeError) as error:
        print(str(error), file=sys.stderr)
        return 1
    print("Current candidate and review evidence match both passing receipts.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
