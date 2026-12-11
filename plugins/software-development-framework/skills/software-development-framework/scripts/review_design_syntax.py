#!/usr/bin/env python3
"""Run the independent syntax review on one exact candidate."""

import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory


SKILL = Path(__file__).resolve().parents[1]
PROFILE = SKILL / "agents" / "syntax-compliance-reviewer.toml"
PARSER = SKILL / "scripts" / "check_design_syntax.py"
FORMATS = ("markdown", "pseudocode", "python", "sql", "sql-like", "ui", "uml")
SCHEMA = {
    "type": "object",
    "additionalProperties": False,
    "required": ["verdict", "diagnostics"],
    "properties": {
        "verdict": {"type": "string", "enum": ["pass", "fail"]},
        "diagnostics": {
            "type": "array",
            "items": {
                "type": "object",
                "additionalProperties": False,
                "required": ["line", "message"],
                "properties": {"line": {"type": "integer"}, "message": {"type": "string"}},
            },
        },
    },
}


def reviewer_environment(home):
    env = {
        key: os.environ[key] for key in (
            "PATH", "LANG", "LC_ALL", "SYSTEMROOT", "OPENAI_API_KEY",
            "HTTPS_PROXY", "HTTP_PROXY", "NO_PROXY", "SSL_CERT_FILE", "SSL_CERT_DIR",
        ) if key in os.environ
    }
    # Use only authentication from the invoking installation, never its config or state.
    auth_home = Path(os.environ.get("CODEX_HOME") or Path.home() / ".codex")
    auth = auth_home / "auth.json"
    if auth.is_file():
        with auth.open("rb") as source:
            fd = os.open(home / "auth.json", os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
            with os.fdopen(fd, "wb") as target:
                shutil.copyfileobj(source, target)
    elif not env.get("OPENAI_API_KEY"):
        raise ValueError("isolated review needs Codex file login or OPENAI_API_KEY")
    env["CODEX_HOME"] = str(home)
    return env


def run_reviewer(candidate, *, profile=PROFILE, schema_definition=SCHEMA):
    executable = shutil.which("codex")
    if executable is None:
        raise ValueError("Codex CLI is unavailable")
    with TemporaryDirectory(prefix="framework-syntax-review-") as location:
        root = Path(location)
        home = root / "codex-home"
        workspace = root / "workspace"
        home.mkdir(mode=0o700)
        workspace.mkdir(mode=0o700)
        shutil.copyfile(profile, home / "config.toml")
        schema = root / "schema.json"
        schema.write_text(json.dumps(schema_definition), encoding="utf-8")
        verdict = root / "verdict.json"
        review = subprocess.run(
            [
                executable, "exec", "--json", "--ephemeral", "--ignore-rules",
                "--skip-git-repo-check", "--sandbox", "read-only", "--strict-config",
                "--output-schema", str(schema), "--output-last-message", str(verdict), "-",
            ],
            cwd=workspace,
            env=reviewer_environment(home),
            input=json.dumps(candidate, ensure_ascii=False).encode("utf-8"),
            capture_output=True,
            check=False,
            timeout=180,
        )
        if review.returncode:
            raise ValueError(f"isolated Codex review failed (exit {review.returncode})")
        events = [json.loads(line) for line in review.stdout.splitlines() if line.strip()]
        starts = [event["thread_id"] for event in events if event["type"] == "thread.started"]
        turns = [event["type"] for event in events if event["type"].startswith("turn.")]
        if len(starts) != 1 or not starts[0] or turns != ["turn.started", "turn.completed"]:
            raise ValueError("expected exactly one independent review turn")
        if any(event["item"]["type"] not in {"agent_message", "reasoning"}
               for event in events if event["type"].startswith("item.")):
            raise ValueError("reviewer used a tool or another excluded capability")
        return starts[0], json.loads(verdict.read_text(encoding="utf-8"))


def validated_verdict(result):
    if not isinstance(result, dict) or set(result) != {"verdict", "diagnostics"}:
        raise ValueError("invalid reviewer result")
    verdict = result["verdict"]
    diagnostics = result["diagnostics"]
    if (verdict not in ("pass", "fail") or not isinstance(diagnostics, list)
            or (verdict == "pass") == bool(diagnostics)):
        raise ValueError("invalid reviewer verdict or diagnostics")
    for entry in diagnostics:
        if (not isinstance(entry, dict) or set(entry) != {"line", "message"}
                or type(entry["line"]) is not int or entry["line"] < 0
                or not isinstance(entry["message"], str) or not entry["message"].strip()):
            raise ValueError("invalid reviewer diagnostic")
    return verdict


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--format", choices=FORMATS, default="markdown")
    cli.add_argument("--dialect")
    cli.add_argument("--require-tests", action="store_true")
    cli.add_argument("--require-behavior", action="store_true")
    cli.add_argument("file", help="draft file or - for standard input")
    args = cli.parse_args()
    if args.dialect and args.format not in {"sql", "sql-like"}:
        cli.error("--dialect applies to --format sql or sql-like")
    if args.require_tests and args.format not in {"markdown", "pseudocode"}:
        cli.error("--require-tests applies to --format markdown or pseudocode")

    if args.require_behavior and args.format not in {"markdown", "pseudocode"}:
        cli.error("--require-behavior applies to --format markdown or pseudocode")

    checks = {
        "format": args.format,
        "dialect": args.dialect.lower() if args.dialect else None,
        "require_tests": args.require_tests,
        "require_behavior": args.require_behavior,
    }
    receipt = {"verdict": "blocked", "sha256": None, "review_thread": None, "diagnostics": [], "checks": checks}
    try:
        source = sys.stdin.buffer.read() if args.file == "-" else Path(args.file).read_bytes()
        receipt["sha256"] = hashlib.sha256(source).hexdigest()
        options = ["--format", args.format]
        if args.dialect:
            options += ["--dialect", args.dialect]
        if args.require_tests:
            options.append("--require-tests")
        if args.require_behavior:
            options.append("--require-behavior")
        parsed = subprocess.run(
            [sys.executable, "-B", str(PARSER), *options, "-"], input=source,
            capture_output=True, check=False, timeout=30,
        )
        parser_error = parsed.stderr.decode("utf-8", errors="replace").strip()
        if parsed.returncode != 0:
            receipt["parser_error"] = parser_error or f"syntax checker failed (exit {parsed.returncode})"
            if "SQL checking requires sqlglot" not in parser_error:
                receipt["verdict"] = "fail"
            print(json.dumps(receipt, ensure_ascii=False))
            return {"fail": 1, "blocked": 2}[receipt["verdict"]]
        packet = {
            **checks,
            "content": source.decode("utf-8-sig"),
            "syntax_checker": {"passed": parsed.returncode == 0, "diagnostics": parser_error},
        }
        receipt["review_thread"], result = run_reviewer(packet)
        receipt["verdict"] = validated_verdict(result)
        receipt["diagnostics"] = result["diagnostics"]
    except (OSError, ValueError, KeyError, TypeError, subprocess.TimeoutExpired) as error:
        receipt["diagnostics"] = [{"line": 0, "message": str(error)}]

    print(json.dumps(receipt, ensure_ascii=False))
    return {"pass": 0, "fail": 1, "blocked": 2}[receipt["verdict"]]


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(main())
