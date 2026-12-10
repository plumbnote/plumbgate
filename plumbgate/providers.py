"""Read-only provider metadata loader (never reads or exposes secrets)."""
from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit, urlunsplit


SECRET_KEY_MARKERS = (
    "api_key",
    "apikey",
    "token",
    "secret",
    "password",
    "passwd",
    "pwd",
    "key",
    "credential",
    "auth",
    "bearer",
    "private",
)


@dataclass(frozen=True)
class ProviderInfo:
    """Safe, read-only metadata for a configured provider."""

    id: str
    name: str
    type: str
    enabled: bool
    default_model: str
    base_url: str

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "name": self.name,
            "type": self.type,
            "enabled": self.enabled,
            "default_model": self.default_model,
            "base_url": self.base_url,
        }


def _is_secret_key(key: str) -> bool:
    lowered = key.lower()
    return any(marker in lowered for marker in SECRET_KEY_MARKERS)


def _sanitize_dict(raw: dict[str, Any]) -> dict[str, Any]:
    return {
        k: v
        for k, v in raw.items()
        if isinstance(k, str) and not _is_secret_key(k)
    }


def _to_str(value: Any, default: str = "") -> str:
    if isinstance(value, str):
        return value
    if value is None:
        return default
    return str(value)


def _to_bool(value: Any, default: bool = True) -> bool:
    if isinstance(value, bool):
        return value
    if isinstance(value, str):
        low = value.strip().lower()
        if low in ("true", "1", "yes", "on"):
            return True
        if low in ("false", "0", "no", "off"):
            return False
    return default


def _display_url(url: str) -> str:
    """Drop user:password@, query and fragment: they can carry credentials (PG-33)."""
    try:
        # Without "//", "user:pw@host/v1" parses as scheme "user": parse it as a netloc instead.
        parts = urlsplit(url if "//" in url else "//" + url)
        netloc = parts.netloc.rpartition("@")[2]
        return urlunsplit((parts.scheme, netloc, parts.path, "", "")).removeprefix("//")
    except ValueError:
        return ""


def _parse_entry(raw: dict[str, Any], fallback_id: str = "") -> ProviderInfo | None:
    safe = _sanitize_dict(raw)
    pid = _to_str(safe.get("id") or fallback_id).strip()
    name = _to_str(safe.get("name") or pid).strip()
    if not pid and not name:
        return None
    if not pid:
        pid = name
    if not name:
        name = pid

    ptype = _to_str(safe.get("type") or safe.get("provider") or "").strip()
    enabled = _to_bool(safe.get("enabled"), default=True)
    default_model = _to_str(safe.get("default_model") or safe.get("model") or "").strip()
    base_url = _display_url(_to_str(safe.get("base_url") or safe.get("url") or "").strip())

    return ProviderInfo(
        id=pid,
        name=name,
        type=ptype,
        enabled=enabled,
        default_model=default_model,
        base_url=base_url,
    )


def default_providers_path() -> Path:
    """Return the default read-only Plumbnote providers.json path."""
    from plumbgate.paths import plumbnote_dir

    return plumbnote_dir() / "providers.json"


def load_provider_metadata(path: str | Path | None = None) -> list[ProviderInfo]:
    """Load read-only provider metadata from ~/.plumbnote/providers.json.

    Missing or malformed files return an empty list. Secret-like keys are
    stripped immediately and never stored, logged, or returned.
    """
    target = Path(path) if path is not None else default_providers_path()
    if not target.exists() or not target.is_file():
        return []

    try:
        with target.open("r", encoding="utf-8") as f:
            data = json.load(f)
    except (OSError, json.JSONDecodeError, UnicodeDecodeError):
        return []

    raw_items: list[tuple[str, dict[str, Any]]] = []

    if isinstance(data, list):
        for idx, item in enumerate(data):
            if isinstance(item, dict):
                raw_items.append((f"provider-{idx}", item))
    elif isinstance(data, dict):
        providers_field = data.get("providers")
        if isinstance(providers_field, list):
            for idx, item in enumerate(providers_field):
                if isinstance(item, dict):
                    raw_items.append((f"provider-{idx}", item))
        elif isinstance(providers_field, dict):
            for key, item in providers_field.items():
                if isinstance(item, dict) and not _is_secret_key(str(key)):
                    raw_items.append((str(key), item))
        else:
            for key, item in data.items():
                if isinstance(item, dict) and not _is_secret_key(str(key)):
                    raw_items.append((str(key), item))
    else:
        return []

    results: list[ProviderInfo] = []
    for fallback_id, raw in raw_items:
        info = _parse_entry(raw, fallback_id=fallback_id)
        if info is not None:
            results.append(info)
    return results
