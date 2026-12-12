#!/usr/bin/env python3
"""Run the independent syntax review on one exact candidate."""

import argparse
from pathlib import Path
import subprocess
import sys

from review_io import digest, emit_verdict, read_source
from review_session import AGENTS, run_reviewer
from syntax_options import add_syntax_options, parser_arguments, syntax_checks


PROFILE = AGENTS / "syntax-compliance-reviewer.toml"
PARSER = Path(__file__).resolve().with_name("check_design_syntax.py")


def review_syntax(source, checks):
    parsed = subprocess.run(
        [sys.executable, "-B", str(PARSER), *parser_arguments(checks), "-"], input=source,
        capture_output=True, check=False, timeout=30,
    )
    diagnostic = parsed.stderr.decode("utf-8", errors="replace").strip()
    if parsed.returncode:
        return {
            "verdict": "blocked" if "SQL checking requires sqlglot" in diagnostic else "fail",
            "parser_error": diagnostic or f"syntax checker failed (exit {parsed.returncode})",
        }
    packet = {
        **checks,
        "content": source.decode("utf-8-sig"),
        "syntax_checker": {"passed": True, "diagnostics": diagnostic},
    }
    return run_reviewer(packet, profile=PROFILE)


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    add_syntax_options(cli)
    cli.add_argument("file", help="draft file or - for standard input")
    args = cli.parse_args()
    checks = syntax_checks(cli, args)
    receipt = {"verdict": "blocked", "sha256": None, "review_thread": None, "diagnostics": [], "checks": checks}
    try:
        source = read_source(args.file)
        receipt["sha256"] = digest(source)
        receipt.update(review_syntax(source, checks))
    except (OSError, ValueError, KeyError, TypeError, subprocess.TimeoutExpired) as error:
        receipt["diagnostics"] = [{"line": 0, "message": str(error)}]
    return emit_verdict(receipt)


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(main())
