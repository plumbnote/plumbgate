"""Non-raising checks for data files the GUI displays inline."""
from __future__ import annotations

import json
from pathlib import Path


def json_warning(path: Path) -> str | None:
    """Return a warning when a JSON file exists but cannot be parsed."""
    if not path.exists():
        return None
    try:
        raw = path.read_text(encoding="utf-8")
    except OSError as exc:
        return f"Could not read {path.name}: {exc}"
    if not raw.strip():
        return f"{path.name} is empty and was not loaded."
    try:
        json.loads(raw)
    except json.JSONDecodeError:
        return f"{path.name} is corrupt and was not loaded."
    return None


def jsonl_warning(path: Path) -> str | None:
    """Return a warning when a JSONL file has malformed lines."""
    if not path.exists():
        return None
    try:
        lines = path.read_text(encoding="utf-8").splitlines()
    except OSError as exc:
        return f"Could not read {path.name}: {exc}"
    bad = 0
    for line in lines:
        if not line.strip():
            continue
        try:
            json.loads(line)
        except json.JSONDecodeError:
            bad += 1
    if bad:
        return f"{path.name} has {bad} malformed line(s). They were skipped."
    return None
