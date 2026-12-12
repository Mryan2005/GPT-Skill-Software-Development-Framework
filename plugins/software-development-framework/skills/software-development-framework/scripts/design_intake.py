#!/usr/bin/env python3
"""Maintain a local, revisioned requirements checklist for /wish and /design."""

import argparse
import json
import os
from pathlib import Path
import sys
from tempfile import NamedTemporaryFile
from uuid import UUID, uuid4

from review_io import digest, has_text_fields


STATUSES = {"confirmed", "pending", "excluded", "deferred"}


def task_directory(project, task):
    key = digest(os.fsencode(project.resolve()))
    home = Path(os.environ.get("CODEX_HOME") or Path.home() / ".codex").expanduser()
    return home / "software-development-framework" / "intake" / key / str(UUID(task))


def read_checkpoint(directory):
    revisions = sorted(directory.glob("*.json"))
    if not revisions:
        raise ValueError("task not found for this project")
    return json.loads(revisions[-1].read_text(encoding="utf-8"))


def validate_checkpoint(packet, checkpoint, complete):
    current = {item["id"]: item for item in checkpoint["items"]}
    reviewed = {item["id"]: item for item in packet["requirements"]}
    for identifier, item in reviewed.items():
        if current.get(identifier) != item:
            raise ValueError(f"{identifier}: reviewed requirement differs from the current checkpoint")
    if complete and (missing := current.keys() - reviewed.keys()):
        raise ValueError("missing checkpoint requirements: " + ", ".join(sorted(missing)))


def write_checkpoint(directory, checkpoint):
    directory.mkdir(parents=True, exist_ok=True, mode=0o700)
    destination = directory / f"{checkpoint['revision']:012}.json"
    with NamedTemporaryFile("w", encoding="utf-8", dir=directory, delete=False) as stream:
        temporary = Path(stream.name)
        try:
            json.dump(checkpoint, stream, ensure_ascii=False, indent=2)
            stream.flush()
            os.fsync(stream.fileno())
            stream.close()
            try:
                os.link(temporary, destination)
            except FileExistsError as error:
                raise ValueError("checkpoint changed; read the latest revision before updating") from error
        finally:
            temporary.unlink(missing_ok=True)
    if json.loads(destination.read_text(encoding="utf-8")) != checkpoint:
        raise ValueError("checkpoint could not be verified after writing")


def apply_changes(checkpoint, changes):
    if not isinstance(changes, list) or not changes:
        raise ValueError("provide a nonempty JSON list of changed items")
    items = checkpoint["items"]
    existing = {item["id"]: index for index, item in enumerate(items)}
    changed = set()
    for change in changes:
        fields = {"source", "text", "status"}
        if not isinstance(change, dict) or not fields <= change.keys() or change.keys() - fields - {"id"}:
            raise ValueError("each item needs source, text and status, and may specify an existing id")
        if not has_text_fields(change, *fields):
            raise ValueError("source, text and status must be nonempty strings")
        if change["status"] not in STATUSES:
            raise ValueError("unknown requirement status")
        if "id" in change:
            identifier = change["id"]
            if not isinstance(identifier, str) or identifier not in existing or identifier in changed:
                raise ValueError("each updated id must exist and occur once per change list")
            old = items[existing[identifier]]
            if all(old[key] == change[key] for key in fields):
                continue
            items[existing[identifier]] = change
            changed.add(identifier)
        else:
            identifier = f"R{len(items) + 1:03}"
            items.append({**change, "id": identifier})
    return checkpoint


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--project", type=Path, required=True, help="project root")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("new")
    commands.add_parser("show").add_argument("task")
    update = commands.add_parser("update")
    update.add_argument("task")
    update.add_argument("revision", type=int)
    args = parser.parse_args()
    try:
        if args.command == "new":
            task = str(uuid4())
            directory = task_directory(args.project, task)
            checkpoint = {"task": task, "revision": 0, "items": []}
            write_checkpoint(directory, checkpoint)
        else:
            directory = task_directory(args.project, args.task)
            checkpoint = read_checkpoint(directory)
            if args.command == "update":
                if checkpoint["revision"] != args.revision:
                    raise ValueError("checkpoint changed; read the latest revision before updating")
                changes = json.loads(sys.stdin.buffer.read().decode("utf-8-sig"))
                apply_changes(checkpoint, changes)
                checkpoint["revision"] += 1
                write_checkpoint(directory, checkpoint)
        print(json.dumps(checkpoint, ensure_ascii=False))
    except (OSError, ValueError) as error:
        print(str(error), file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")
    sys.exit(main())
