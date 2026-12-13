"""Shared data-dir, settings, and core-API access for every GUI page.

Pages construct with ``Page(ctx, parent)`` and read paths from this object.
They must not import secret material. Provider lines are names and models only.
"""
from __future__ import annotations

import json
import os
from pathlib import Path

from PySide6.QtCore import QFileSystemWatcher, QObject, QTimer, Signal

from plumbgate.paths import (
    audit_path,
    default_data_dir,
    ensure_data_dir,
    plumbnote_dir,
    policies_dir,
    queue_path,
    settings_path,
)


_THEME_VALUES = ("system", "dark", "light")
_KNOWN_KEYS = {"theme", "reviewer", "geometry", "splitters", "sync_plumbcenter_theme", "check_updates", "guide_shown"}
_THEME_ALIASES = {"auto": "system", "default": "system"}


def _file_signature(path: Path):
    """Cheap change token for a file: (mtime_ns, size), or None when missing."""
    try:
        st = path.stat()
    except OSError:
        return None
    return (st.st_mtime_ns, st.st_size)


class GuiContext(QObject):
    """Services for Policy Studio, Approval Queue, Audit Trail, and Settings."""

    theme_changed = Signal(str)
    reviewer_changed = Signal(str)
    providers_changed = Signal()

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
        # PlumbCenter files live next to providers.json (read-only; never written).
        self._plumbnote_dir = (
            self._providers_path.parent if self._providers_path is not None else plumbnote_dir()
        )
        self._data: dict = {
            "theme": "system",
            "reviewer": "",
            "geometry": "",
            "splitters": {},
            "sync_plumbcenter_theme": True,
            "check_updates": True,
            "guide_shown": False,
        }
        self._extra: dict = {}
        self.settings_warning: str | None = self._load_settings()
        self._watcher: QFileSystemWatcher | None = None
        self._debounce: QTimer | None = None
        self._save_timer: QTimer | None = None
        self._seen: dict = {}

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

    def providers_file(self) -> Path:
        if self._providers_path is not None:
            return self._providers_path
        return self._plumbnote_dir / "providers.json"

    def plumbcenter_settings_file(self) -> Path:
        return self._plumbnote_dir / "settings.json"

    def sync_plumbcenter_theme(self) -> bool:
        return bool(self._data.get("sync_plumbcenter_theme", True))

    def set_sync_plumbcenter_theme(self, enabled: bool) -> None:
        self._data["sync_plumbcenter_theme"] = bool(enabled)
        self._save_settings()
        if enabled:
            self._apply_plumbcenter_theme()

    def check_updates(self) -> bool:
        """Whether the app may ask GitHub for a newer release at start-up (and the env var allows it)."""
        from plumbgate.updater import disabled_by_env

        return bool(self._data.get("check_updates", True)) and not disabled_by_env()

    def set_check_updates(self, enabled: bool) -> None:
        self._data["check_updates"] = bool(enabled)
        self._save_settings()

    def guide_shown(self) -> bool:
        """Whether the first-run guided tour has been opened once already."""
        return bool(self._data.get("guide_shown", False))

    def set_guide_shown(self) -> None:
        self._data["guide_shown"] = True
        self._save_settings()

    def splitter_state(self, name: str) -> str:
        value = self._data.get("splitters", {}).get(name, "")
        return value if isinstance(value, str) else ""

    def set_splitter_state(self, name: str, hex_value: str) -> None:
        """Remember a splitter layout; the write is debounced so drags stay cheap."""
        splitters = self._data.setdefault("splitters", {})
        if splitters.get(name) == hex_value:
            return
        splitters[name] = hex_value
        if self._save_timer is None:
            self._save_timer = QTimer(self)
            self._save_timer.setSingleShot(True)
            self._save_timer.setInterval(400)
            self._save_timer.timeout.connect(self._save_settings)
        self._save_timer.start()

    def flush(self) -> None:
        """Write any debounced settings now (called when the window closes)."""
        if self._save_timer is not None and self._save_timer.isActive():
            self._save_timer.stop()
            self._save_settings()

    # -- live sync with PlumbCenter (~/.plumbnote) -------------------------------

    def start_watching(self) -> None:
        """Watch providers.json and PlumbCenter's settings.json (read-only)."""
        if self._watcher is not None:
            return
        self._watcher = QFileSystemWatcher(self)
        self._debounce = QTimer(self)
        self._debounce.setSingleShot(True)
        self._debounce.setInterval(250)
        self._debounce.timeout.connect(self.check_external)
        self._watcher.fileChanged.connect(self._schedule_check)
        self._watcher.directoryChanged.connect(self._schedule_check)
        self._seen = self._signatures()
        self._rewatch()
        # Adopt the PlumbCenter theme on startup, like a live change.
        self._apply_plumbcenter_theme()

    def stop_watching(self) -> None:
        if self._debounce is not None:
            self._debounce.stop()
        if self._watcher is not None:
            paths = self._watcher.files() + self._watcher.directories()
            if paths:
                self._watcher.removePaths(paths)

    def _signatures(self) -> dict:
        return {
            "providers": _file_signature(self.providers_file()),
            "settings": _file_signature(self.plumbcenter_settings_file()),
        }

    def _schedule_check(self, _path: str = "") -> None:
        if self._debounce is not None:
            self._debounce.start()

    def _rewatch(self) -> None:
        """(Re)register paths: atomic writers replace files, which drops the watch."""
        if self._watcher is None:
            return
        watched = set(self._watcher.files()) | set(self._watcher.directories())
        directory = self._plumbnote_dir
        targets = [directory if directory.is_dir() else directory.parent]
        targets += [f for f in (self.providers_file(), self.plumbcenter_settings_file()) if f.is_file()]
        fresh = [str(p) for p in targets if str(p) not in watched and p.exists()]
        if fresh:
            self._watcher.addPaths(fresh)

    def check_external(self) -> bool:
        """Emit change signals if PlumbCenter files changed. Also a polling fallback."""
        self._rewatch()
        now = self._signatures()
        changed = False
        if now["providers"] != self._seen.get("providers"):
            self._seen["providers"] = now["providers"]
            changed = True
            self.providers_changed.emit()
        if now["settings"] != self._seen.get("settings"):
            self._seen["settings"] = now["settings"]
            changed = True
            self._apply_plumbcenter_theme()
        return changed

    def _apply_plumbcenter_theme(self) -> None:
        if not self.sync_plumbcenter_theme():
            return
        try:
            raw = json.loads(self.plumbcenter_settings_file().read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return
        if not isinstance(raw, dict):
            return
        value = raw.get("theme")
        if not isinstance(value, str):
            return
        value = value.strip().lower()
        value = _THEME_ALIASES.get(value, value)
        if value in _THEME_VALUES and value != self.theme_preference():
            self.set_theme_preference(value)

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
            return load_provider_metadata(self.providers_file())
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
        splitters = raw.get("splitters", {})
        self._data["splitters"] = (
            {k: v for k, v in splitters.items() if isinstance(k, str) and isinstance(v, str)}
            if isinstance(splitters, dict)
            else {}
        )
        sync = raw.get("sync_plumbcenter_theme", True)
        self._data["sync_plumbcenter_theme"] = sync if isinstance(sync, bool) else True
        updates = raw.get("check_updates", True)
        self._data["check_updates"] = updates if isinstance(updates, bool) else True
        self._data["guide_shown"] = raw.get("guide_shown") is True
        self._extra = {key: value for key, value in raw.items() if key not in _KNOWN_KEYS}
        return None

    def _save_settings(self) -> None:
        payload = dict(self._extra)
        payload.update(
            {
                "theme": self.theme_preference(),
                "reviewer": self.reviewer(),
                "geometry": self.geometry_hex(),
                "splitters": dict(self._data.get("splitters", {})),
                "sync_plumbcenter_theme": self.sync_plumbcenter_theme(),
                "check_updates": bool(self._data.get("check_updates", True)),
                "guide_shown": bool(self._data.get("guide_shown", False)),
            }
        )
        path = self._settings_path
        path.parent.mkdir(parents=True, exist_ok=True)
        temp = path.with_suffix(path.suffix + ".tmp")
        temp.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
        os.replace(temp, path)
