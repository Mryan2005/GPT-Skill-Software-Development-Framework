"""Validate the exact design, reviewed artifacts and independent receipts together."""

from pathlib import Path

from dev_snapshot import approved_test_snapshot
from review_io import digest
from syntax_options import FORMATS, NATIVE_CHECKS


ARTIFACT_FORMATS = set(FORMATS) - {"markdown"}
SOURCE_SUFFIXES = {".py": "python", ".pyi": "python", ".sql": "sql"}


def matches(receipt, expected):
    return (
        isinstance(receipt, dict) and receipt.get("verdict") == "pass"
        and isinstance(receipt.get("review_thread"), str) and bool(receipt["review_thread"])
        and receipt.get("sha256") == expected
    )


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
