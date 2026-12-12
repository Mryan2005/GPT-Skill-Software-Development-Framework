#!/usr/bin/env python3
"""Require passing receipts for the current design, review evidence and candidate bytes."""

import argparse
import json
from pathlib import Path
import sys

from design_intake import read_checkpoint, task_directory, validate_checkpoint
from design_receipts import verify_design_evidence
from review_io import read_source
from syntax_options import add_syntax_options, syntax_checks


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
    add_syntax_options(cli, allow_native=True)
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
    expected_checks = syntax_checks(cli, args)
    try:
        raw = args.packet.read_bytes()
        packet = json.loads(raw.decode("utf-8-sig"))
        logic = json.loads(args.logic_receipt.read_bytes())
        syntax = json.loads(args.syntax_receipt.read_bytes())
        artifact_receipts = json.loads(args.artifact_receipts.read_bytes()) if args.artifact_receipts else None
        if args.task is not None:
            checkpoint = read_checkpoint(task_directory(args.project, args.task))
            validate_checkpoint(packet, checkpoint, args.scope == "complete")
        source = read_source(args.file)
        verify_design_evidence(raw, packet, logic, syntax, source, expected_checks, artifact=args.artifact,
                               artifact_receipts=artifact_receipts)
    except (OSError, ValueError, KeyError, TypeError, AttributeError) as error:
        print(str(error), file=sys.stderr)
        return 1
    print("Current candidate and review evidence match both passing receipts.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
