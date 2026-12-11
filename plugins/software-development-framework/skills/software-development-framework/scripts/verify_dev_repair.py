#!/usr/bin/env python3
"""Check that the same acceptance assertion failed before a repair and passed afterward."""

import argparse
import hashlib
import json
from pathlib import Path
import re
import sys


def read_receipt(path):
    raw = path.read_bytes()
    receipt = json.loads(raw.decode("utf-8-sig"))
    if not isinstance(receipt, dict):
        raise ValueError("an acceptance receipt must be a JSON object")
    for key in ("junit_sha256", "command_sha256", "mapping_sha256"):
        if not isinstance(receipt.get(key), str) or not re.fullmatch(r"[0-9a-f]{64}", receipt[key]):
            raise ValueError(f"record a fresh acceptance receipt with {key}: {path}")
    return receipt, hashlib.sha256(raw).hexdigest()


def verify(before, after, test_files, witnesses):
    for key in ("command_sha256", "mapping_sha256", "task", "intake_revision", "design_sha256", "handoff_sha256", "scope"):
        if before.get(key) != after.get(key):
            raise ValueError(f"acceptance runs differ in {key}")
    if not before.get("scope") or before["status"] != "incomplete" or after["status"] != "passed":
        raise ValueError("expected a failing baseline and a complete passing repair")
    if before["junit_sha256"] == after["junit_sha256"]:
        raise ValueError("baseline and repair must use different test reports")
    old, new = before.get("snapshot"), after.get("snapshot")
    if not isinstance(old, dict) or not isinstance(new, dict) or old.keys() != new.keys():
        raise ValueError("use the same snapshot paths for both runs")
    for path in test_files:
        if not old.get(path) or old[path] != new.get(path):
            raise ValueError(f"acceptance test or fixture changed or was not captured: {path}")
    if not any(old[path] != new[path] for path in old.keys() - set(test_files)):
        raise ValueError("repair snapshot must include a changed implementation or behavior file")

    assertions = before.get("assertion_failures", [])
    for identifier, selector in witnesses:
        left = before["requirements"].get(identifier, {}).get("tests", {})
        right = after["requirements"].get(identifier, {}).get("tests", {})
        if (identifier not in before["scope"] or left.get(selector) != "failed"
                or selector not in assertions or right.get(selector) != "passed"):
            raise ValueError(f"{identifier}: {selector} must fail a reported assertion before and pass after")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("before", type=Path, help="acceptance JSON for the original implementation")
    parser.add_argument("after", type=Path, help="acceptance JSON for the repaired implementation")
    parser.add_argument("--test-file", action="append", required=True, help="unchanged snapshot path of a test or fixture")
    parser.add_argument("--witness", action="append", nargs=2, required=True, metavar=("REQUIREMENT", "SELECTOR"))
    args = parser.parse_args()
    try:
        before, before_sha = read_receipt(args.before)
        after, after_sha = read_receipt(args.after)
        verify(before, after, args.test_file, args.witness)
        result = {"verdict": "pass", "before_sha256": before_sha, "after_sha256": after_sha,
                  "witnesses": args.witness}
    except (OSError, ValueError, KeyError, TypeError, AttributeError) as error:
        result = {"verdict": "fail", "diagnostic": str(error)}
    print(json.dumps(result, ensure_ascii=False))
    return 0 if result["verdict"] == "pass" else 1


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(main())
