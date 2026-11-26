"""Default data directory and file paths for PlumbGate."""
from __future__ import annotations

import os
from pathlib import Path


ENV_HOME = "PLUMBGATE_HOME"
ENV_PLUMBNOTE_HOME = "PLUMBNOTE_HOME"


def default_data_dir() -> Path:
    """Return the PlumbGate data directory (~/.plumbgate or $PLUMBGATE_HOME)."""
    override = os.environ.get(ENV_HOME)
    if override and override.strip():
        return Path(override.strip()).expanduser()
    return Path.home() / ".plumbgate"


def plumbnote_dir() -> Path:
    """Return the Plumbnote/PlumbCenter directory (~/.plumbnote or $PLUMBNOTE_HOME).

    PlumbGate only ever *reads* ``providers.json`` and ``settings.json`` here.
    """
    override = os.environ.get(ENV_PLUMBNOTE_HOME)
    if override and override.strip():
        return Path(override.strip()).expanduser()
    return Path.home() / ".plumbnote"


def policies_dir(data_dir: str | Path | None = None) -> Path:
    """Return the policies subdirectory inside the data directory."""
    base = Path(data_dir) if data_dir is not None else default_data_dir()
    return base / "policies"


def queue_path(data_dir: str | Path | None = None) -> Path:
    """Return the approval queue JSON file path."""
    base = Path(data_dir) if data_dir is not None else default_data_dir()
    return base / "queue.json"


def audit_path(data_dir: str | Path | None = None) -> Path:
    """Return the audit log JSONL file path."""
    base = Path(data_dir) if data_dir is not None else default_data_dir()
    return base / "audit.jsonl"


def settings_path(data_dir: str | Path | None = None) -> Path:
    """Return the settings JSON file path."""
    base = Path(data_dir) if data_dir is not None else default_data_dir()
    return base / "settings.json"


def ensure_data_dir(data_dir: str | Path | None = None) -> Path:
    """Ensure the data directory and its policies subdirectory exist."""
    base = Path(data_dir) if data_dir is not None else default_data_dir()
    base.mkdir(parents=True, exist_ok=True)
    (base / "policies").mkdir(parents=True, exist_ok=True)
    return base
