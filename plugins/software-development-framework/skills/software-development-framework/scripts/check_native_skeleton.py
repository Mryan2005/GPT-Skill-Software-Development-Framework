#!/usr/bin/env python3
"""Record a project syntax check on the exact bytes of an external skeleton."""

import argparse
import json
from pathlib import Path
import subprocess
import sys

from verify_design_receipts import digest


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--project", type=Path, help="working directory for the project checker")
    parser.add_argument("file", type=Path, help="candidate source file")
    parser.add_argument("command", nargs=argparse.REMAINDER, help="checker after --, with {source} for the candidate")
    args = parser.parse_args()
    command = args.command[1:] if args.command[:1] == ["--"] else args.command
    if not command or not any("{source}" in arg for arg in command[1:]):
        parser.error("provide the project syntax check and its {source} argument")
    receipt = {"kind": "native", "verdict": "blocked", "sha256": None, "exit_code": None, "command": command}
    try:
        source = args.file.resolve(strict=True)
        receipt["sha256"] = digest(source.read_bytes())
        invoked = [arg.replace("{source}", str(source)) for arg in command]
        result = subprocess.run(invoked, cwd=args.project, stdout=sys.stderr, check=False)
        receipt["exit_code"] = result.returncode
        if digest(source.read_bytes()) != receipt["sha256"]:
            raise ValueError("candidate source changed while its syntax was checked")
        receipt["verdict"] = "fail" if result.returncode else "pass"
    except (OSError, ValueError) as error:
        receipt["diagnostic"] = str(error)
    print(json.dumps(receipt, ensure_ascii=False))
    return {"pass": 0, "fail": 1, "blocked": 2}[receipt["verdict"]]


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(main())
