"""Shared input checks for development against a sealed design revision."""

import json
from pathlib import Path

from design_receipts import verify_artifact_receipts
from review_io import digest


def add_handoff_options(cli):
    cli.add_argument("--handoff", type=Path, help="approved design-to-development handoff")
    cli.add_argument("--handoff-sha256", help="handoff fingerprint supplied by the coordinator")
    cli.add_argument("--developer", help="development agent thread ID for --handoff")


def check_handoff_options(cli, args):
    if args.handoff:
        if getattr(args, "design", None) or not args.handoff_sha256 or not args.developer:
            suffix = ", and replaces --design" if hasattr(args, "design") else ""
            cli.error("--handoff requires --handoff-sha256 and --developer" + suffix)
    elif args.handoff_sha256 or args.developer:
        cli.error("--handoff-sha256 and --developer require --handoff")


def handoff_task(handoff, requested):
    sealed = handoff.get("task")
    if sealed and requested and sealed != requested:
        raise ValueError("task does not match the sealed handoff")
    return sealed or requested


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
