"""Identify the project files covered by a development acceptance run."""

import os
from pathlib import Path
import subprocess

from review_io import digest


def project_relative_file(name):
    if not isinstance(name, str) or not name.strip():
        raise ValueError("snapshot entries must name project-relative files")
    path = Path(name)
    if path.is_absolute() or ".." in path.parts or not path.parts:
        raise ValueError(f"snapshot path must be relative to the project: {name}")
    return path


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


def snapshot_paths(project, paths):
    root = project.resolve(strict=True)
    snapshot = {}
    for name in paths:
        requested = project_relative_file(name)
        path = (root / requested).resolve()
        if not path.is_relative_to(root):
            raise ValueError(f"snapshot path resolves outside the project: {name}")
        key = requested.as_posix()
        if path.exists() and not path.is_file():
            raise ValueError(f"snapshot entries must be files: {name}")
        snapshot[key] = digest(path.read_bytes()) if path.exists() else None
    if not any(value is not None for value in snapshot.values()):
        raise ValueError('acceptance snapshot must contain an existing project file')
    return snapshot


def check_snapshot(project, expected):
    if not isinstance(expected, dict) or not expected:
        raise ValueError("acceptance snapshot needs at least one project file")
    actual = snapshot_paths(project, expected)
    if actual.keys() != expected.keys():
        raise ValueError('acceptance snapshot paths must be in normalized form')
    changed = [path for path in sorted(expected) if actual[path] != expected[path]]
    if changed:
        raise ValueError("acceptance evidence is stale for: " + ", ".join(changed))


def check_approved_tests(expected, snapshot):
    if not expected:
        return
    if not isinstance(snapshot, dict):
        raise ValueError("approved test files must be included in the acceptance snapshot")
    changed = sorted(path for path, fingerprint in expected.items() if snapshot.get(path) != fingerprint)
    if changed:
        raise ValueError("acceptance test or fixture differs from the approved design: " + ", ".join(changed))


def git_output(project, command, *, diff_has_exit_code=False):
    result = subprocess.run(["git", *command], cwd=project, capture_output=True, check=False)
    if result.returncode and not (diff_has_exit_code and result.returncode == 1):
        raise ValueError(result.stderr.decode("utf-8", errors="replace").strip() or "git could not read the project")
    return result.stdout


def tracked_change(project, base, snapshot):
    """Return the current diff for the files covered by an acceptance run."""
    check_snapshot(project, snapshot)
    commit = git_output(project, ["rev-parse", "--verify", "--end-of-options", f"{base}^{{commit}}"]).decode().strip()
    scope = [f":(literal){path}" for path in snapshot]
    options = ["--no-ext-diff", "--no-textconv", "--no-color"]
    tracked = git_output(project, ["diff", *options, "--relative", "--no-renames", commit, "--", *scope])
    untracked = git_output(project, ["ls-files", "--others", "-z", "--", *scope])
    changes = [tracked]
    for name in filter(None, untracked.split(b"\0")):
        changes.append(git_output(project, ["diff", "--no-index", *options, "--", os.devnull, os.fsdecode(name)],
                                  diff_has_exit_code=True))
    return commit, b"".join(changes).decode("utf-8", errors="replace")
