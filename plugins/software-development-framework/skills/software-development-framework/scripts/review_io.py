"""Byte-exact review inputs and the shared JSON verdict protocol."""

import hashlib
import json
from pathlib import Path
import sys


def read_source(file):
    return sys.stdin.buffer.read() if file == "-" else Path(file).read_bytes()


def digest(content):
    return hashlib.sha256(content).hexdigest()


def nonempty(value):
    return isinstance(value, str) and bool(value.strip())


def has_text_fields(record, *fields):
    return isinstance(record, dict) and all(nonempty(record.get(key)) for key in fields)


def emit_verdict(receipt):
    print(json.dumps(receipt, ensure_ascii=False))
    return {"pass": 0, "coverage-only": 0, "fail": 1, "blocked": 2}[receipt["verdict"]]
