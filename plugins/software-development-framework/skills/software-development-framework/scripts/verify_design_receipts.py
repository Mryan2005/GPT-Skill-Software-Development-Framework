#!/usr/bin/env python3
"""Require passing receipts for the current design, review evidence and candidate bytes."""

import argparse
import hashlib
import json
from pathlib import Path
import sys


def digest(content):
    return hashlib.sha256(content).hexdigest()


def matches(receipt, expected):
    return (
        isinstance(receipt, dict) and receipt.get("verdict") == "pass"
        and isinstance(receipt.get("review_thread"), str) and bool(receipt["review_thread"])
        and receipt.get("sha256") == expected
    )


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("packet", type=Path, help="exact JSON sent to the logic reviewer")
    cli.add_argument("logic_receipt", type=Path)
    cli.add_argument("syntax_receipt", type=Path)
    cli.add_argument("file", help="exact candidate or - for standard input")
    cli.add_argument("--artifact", help="key in the reviewed packet's artifacts for a separate skeleton")
    args = cli.parse_args()
    try:
        raw = args.packet.read_bytes()
        packet = json.loads(raw.decode("utf-8-sig"))
        logic = json.loads(args.logic_receipt.read_bytes())
        syntax = json.loads(args.syntax_receipt.read_bytes())
        source = sys.stdin.buffer.read() if args.file == "-" else Path(args.file).read_bytes()
        design = packet["design"].encode("utf-8")
        if not matches(logic, digest(raw)) or logic.get("design_sha256") != digest(design):
            raise ValueError("logic review does not pass for the current design and evidence")
        candidate = packet["artifacts"][args.artifact].encode("utf-8") if args.artifact else design
        if source != candidate or not matches(syntax, digest(source)):
            raise ValueError("syntax review does not pass for the candidate in this logic review")
    except (OSError, ValueError, KeyError, TypeError, AttributeError) as error:
        print(str(error), file=sys.stderr)
        return 1
    print("Current candidate and review evidence match both passing receipts.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
