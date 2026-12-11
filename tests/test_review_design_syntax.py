from contextlib import redirect_stdout
import hashlib
import importlib.util
import io
import json
import os
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch


SCRIPT = Path(__file__).resolve().parents[1] / "plugins/software-development-framework/skills/software-development-framework/scripts/review_design_syntax.py"
SPEC = importlib.util.spec_from_file_location("review_design_syntax", SCRIPT)
reviewer = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(reviewer)


class ReviewSyntaxTests(unittest.TestCase):
    def test_reviewer_uses_fresh_home_and_only_candidate_context(self):
        packet = {"format": "pseudocode", "content": "return x", "syntax_checker": {"passed": False}}
        launched_homes = []

        def fake_codex(command, **kwargs):
            home = Path(kwargs["env"]["CODEX_HOME"])
            launched_homes.append(home)
            self.assertEqual(set(p.name for p in home.iterdir()), {"auth.json", "config.toml"})
            self.assertEqual((home / "auth.json").stat().st_mode & 0o777, 0o600)
            profile = (home / "config.toml").read_text()
            for setting in ("shell_tool = false", "use_memories = false",
                            "generate_memories = false", 'persistence = "none"'):
                self.assertIn(setting, profile)
            self.assertEqual(list(kwargs["cwd"].iterdir()), [])
            self.assertNotIn("CODEX_THREAD_ID", kwargs["env"])
            self.assertNotIn("AUTHOR_MEMORY", kwargs["env"])
            self.assertNotIn("resume", command)
            self.assertNotIn("fork", command)
            self.assertIn("--ephemeral", command)
            self.assertEqual(json.loads(kwargs["input"]), packet)
            result_file = Path(command[command.index("--output-last-message") + 1])
            result_file.write_text('{"verdict":"fail","diagnostics":[{"line":1,"message":"invalid"}]}')
            events = [
                {"type": "thread.started", "thread_id": f"new-thread-{len(launched_homes)}"},
                {"type": "turn.started"},
                {"type": "turn.completed"},
            ]
            return subprocess.CompletedProcess(
                command, 0, "\n".join(map(json.dumps, events)).encode(), b""
            )

        with TemporaryDirectory() as directory:
            origin = Path(directory)
            (origin / "auth.json").write_text("test auth only")
            (origin / "AGENTS.md").write_text("author-only instructions")
            (origin / "history.jsonl").write_text("author history")
            (origin / "memories").mkdir()
            with patch.dict(os.environ, {
                "CODEX_HOME": str(origin),
                "CODEX_THREAD_ID": "author-thread",
                "AUTHOR_MEMORY": "private",
            }), patch.object(reviewer.shutil, "which", return_value="/local/codex"), patch.object(
                reviewer.subprocess, "run", side_effect=fake_codex
            ):
                first_id, _ = reviewer.run_reviewer(packet)
                second_id, _ = reviewer.run_reviewer(packet)
        self.assertNotEqual(first_id, second_id)
        self.assertNotEqual(*launched_homes)
        self.assertTrue(all(not home.exists() for home in launched_homes))

    def test_reviewer_cannot_override_parser_failure(self):
        source = b"def broken()\n    return 1\n"
        output = io.StringIO()
        with patch.object(reviewer.sys, "argv", ["review_design_syntax.py", "--format", "pseudocode", "-"]), patch.object(
            reviewer.sys, "stdin", io.TextIOWrapper(io.BytesIO(source))
        ), patch.object(
            reviewer, "run_reviewer", return_value=("independent-thread", {"verdict": "pass", "diagnostics": []})
        ), redirect_stdout(output):
            self.assertEqual(reviewer.main(), 1)
        receipt = json.loads(output.getvalue())
        self.assertEqual(receipt["verdict"], "fail")
        self.assertEqual(receipt["sha256"], hashlib.sha256(source).hexdigest())
        self.assertIn("expected ':'", receipt["parser_error"])

    def test_unavailable_reviewer_keeps_save_blocked(self):
        output = io.StringIO()
        with patch.object(reviewer.sys, "argv", ["review_design_syntax.py", "--format", "python", "-"]), patch.object(
            reviewer.sys, "stdin", io.TextIOWrapper(io.BytesIO(b"x = 1\n"))
        ), patch.object(
            reviewer, "run_reviewer", side_effect=ValueError("missing reviewer")
        ), redirect_stdout(output):
            self.assertEqual(reviewer.main(), 2)
        self.assertEqual(json.loads(output.getvalue())["verdict"], "blocked")


if __name__ == "__main__":
    unittest.main()
