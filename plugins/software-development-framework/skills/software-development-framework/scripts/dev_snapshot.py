"""Identify the project files covered by a development acceptance run."""

import hashlib
from pathlib import Path


def snapshot_paths(project, paths):
    root = project.resolve(strict=True)
    snapshot = {}
    for name in paths:
        if not isinstance(name, str) or not name.strip():
            raise ValueError("snapshot entries must name project-relative files")
        requested = Path(name)
        if requested.is_absolute() or ".." in requested.parts or not requested.parts:
            raise ValueError(f"snapshot path must be relative to the project: {name}")
        path = (root / requested).resolve()
        if not path.is_relative_to(root):
            raise ValueError(f"snapshot path resolves outside the project: {name}")
        key = requested.as_posix()
        if path.exists() and not path.is_file():
            raise ValueError(f"snapshot entries must be files: {name}")
        snapshot[key] = hashlib.sha256(path.read_bytes()).hexdigest() if path.exists() else None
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
