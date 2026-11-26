"""Shared data-dir, settings, and core-API access for every GUI page.

Pages construct with ``Page(ctx, parent)`` and read paths from this object.
They must not import secret material. Provider lines are names and models only.
"""
from __future__ import annotations

import json
import os
from pathlib import Path

from PySide6.QtCore import QObject, Signal

from plumbgate.paths import (
    audit_path,
    default_data_dir,
    ensure_data_dir,
    policies_dir,
    queue_path,
    settings_path,
)


_THEME_VALUES = ("system", "dark", "light")


class GuiContext(QObject):
    """Services for Policy Studio, Approval Queue, Audit Trail, and Settings."""

    theme_changed = Signal(str)
    reviewer_changed = Signal(str)

    def __init__(
        self,
        data_dir: str | Path | None = None,
        parent: QObject | None = None,
        providers_path: str | Path | None = None,
    ) -> None:
        super().__init__(parent)
        self._data_dir = Path(data_dir) if data_dir is not None else default_data_dir()
        ensure_data_dir(self._data_dir)
        self._policies = policies_dir(self._data_dir)
        self._queue = queue_path(self._data_dir)
        self._audit = audit_path(self._data_dir)
        self._settings_path = settings_path(self._data_dir)
        self._providers_path = Path(providers_path) if providers_path is not None else None
        self._data: dict = {"theme": "system", "reviewer": "", "geometry": ""}
        self._extra: dict = {}
        self.settings_warning: str | None = self._load_settings()

    @property
    def data_dir(self) -> Path:
        return self._data_dir

    def policies_dir(self) -> Path:
        self._policies.mkdir(parents=True, exist_ok=True)
        return self._policies

    def queue_path(self) -> Path:
        return self._queue

    def audit_path(self) -> Path:
        return self._audit

    def settings_path(self) -> Path:
        return self._settings_path

    def theme_preference(self) -> str:
        value = self._data.get("theme", "system")
        return value if value in _THEME_VALUES else "system"

    def resolved_theme(self) -> str:
        from plumbgate.gui.theme import resolve_theme

        return resolve_theme(self.theme_preference())

    def set_theme_preference(self, preference: str) -> None:
        if preference not in _THEME_VALUES:
            return
        self._data["theme"] = preference
        self._save_settings()
        from plumbgate.gui.theme import apply_theme, resolve_theme
        from PySide6.QtWidgets import QApplication

        resolved = resolve_theme(preference)
        app = QApplication.instance()
        if app is not None:
            apply_theme(app, resolved)
        self.theme_changed.emit(resolved)

    def reviewer(self) -> str:
        value = self._data.get("reviewer", "")
        return value if isinstance(value, str) else ""

    def set_reviewer(self, name: str) -> None:
        cleaned = (name or "").strip()
        if cleaned == self.reviewer():
            return
        self._data["reviewer"] = cleaned
        self._save_settings()
        self.reviewer_changed.emit(cleaned)

    def geometry_hex(self) -> str:
        value = self._data.get("geometry", "")
        return value if isinstance(value, str) else ""

    def set_geometry_hex(self, hex_value: str) -> None:
        self._data["geometry"] = hex_value or ""
        self._save_settings()

    def make_queue(self):
        from plumbgate.approvals import ApprovalQueue

        return ApprovalQueue(self._queue)

    def make_audit(self):
        from plumbgate.audit import AuditLog

        return AuditLog(self._audit)

    def load_providers(self) -> list:
        """Load read-only provider metadata. Never reads secrets, keyring, or DPAPI."""
        from plumbgate.providers import load_provider_metadata

        try:
            return load_provider_metadata(self._providers_path)
        except Exception:
            return []

    def provider_lines(self) -> list[str]:
        """Names, types, models, and enabled state only. Never secrets or raw provider JSON."""
        lines: list[str] = []
        for info in self.load_providers():
            model = info.default_model or "no default model"
            state = "enabled" if info.enabled else "disabled"
            kind = info.type or "provider"
            lines.append(f"{info.name} · {kind} · {model} · {state}")
        return lines

    def _load_settings(self) -> str | None:
        path = self._settings_path
        if not path.exists():
            return None
        try:
            raw = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            return f"{path.name} is corrupt. Defaults were used."
        if not isinstance(raw, dict):
            return f"{path.name} is corrupt. Defaults were used."
        theme = raw.get("theme", "system")
        reviewer = raw.get("reviewer", "")
        geometry = raw.get("geometry", "")
        self._data["theme"] = theme if theme in _THEME_VALUES else "system"
        self._data["reviewer"] = reviewer if isinstance(reviewer, str) else ""
        self._data["geometry"] = geometry if isinstance(geometry, str) else ""
        self._extra = {
            key: value
            for key, value in raw.items()
            if key not in {"theme", "reviewer", "geometry"}
        }
        return None

    def _save_settings(self) -> None:
        payload = dict(self._extra)
        payload.update(
            {
                "theme": self.theme_preference(),
                "reviewer": self.reviewer(),
                "geometry": self.geometry_hex(),
            }
        )
        path = self._settings_path
        path.parent.mkdir(parents=True, exist_ok=True)
        temp = path.with_suffix(path.suffix + ".tmp")
        temp.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
        os.replace(temp, path)
