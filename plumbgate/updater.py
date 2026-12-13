"""Update check: is there a newer PlumbGate release on GitHub? (PlumbCenter's updater approach.)

One unauthenticated GET to https://api.github.com/repos/plumbnote/plumbgate/releases/latest
with a fixed User-Agent. No token, no identifier, no usage data: nothing is sent beyond the
request itself. Redirects may only stay on api.github.com over https. Nothing is downloaded or
installed; the result is a message with the release link.

Turned off by PLUMBGATE_NO_UPDATE_CHECK (any non-empty value except 0) or, in the desktop app,
by the "Check for updates" setting. The CLI never checks on its own: only `plumbgate update-check`.
"""
from __future__ import annotations

import json
import os
import re
from dataclasses import dataclass
from typing import Callable, Optional
from urllib.parse import urlsplit

from . import __version__

REPO = "plumbnote/plumbgate"
API_HOST = "api.github.com"
LATEST_URL = f"https://{API_HOST}/repos/{REPO}/releases/latest"
ENV_VAR = "PLUMBGATE_NO_UPDATE_CHECK"
_UA = "plumbgate-update-check"


class UpdaterError(Exception):
    pass


@dataclass(frozen=True)
class UpdateResult:
    current: str
    latest: Optional[str]
    url: str
    update_available: bool
    message: str


_VER = re.compile(r"(\d+)(?:\.(\d+))?(?:\.(\d+))?")


def parse_version(text: Optional[str]) -> Optional[tuple[int, int, int]]:
    """'v1.2.3', '1.2', '1.2.3rc1' -> (1, 2, 3). None when there is no number."""
    m = _VER.search(str(text or "").strip().lstrip("vV"))
    return tuple(int(g) if g else 0 for g in m.groups()) if m else None  # type: ignore[return-value]


def is_newer(latest: Optional[str], current: Optional[str]) -> bool:
    a, b = parse_version(latest), parse_version(current)
    return a is not None and b is not None and a > b


def disabled_by_env() -> bool:
    return os.environ.get(ENV_VAR, "").strip() not in ("", "0")


def _https_api(url: str) -> bool:
    parts = urlsplit(url)
    return parts.scheme == "https" and (parts.hostname or "").lower() == API_HOST and not parts.username


def _redirect_handler():
    """Follow redirects only to https://api.github.com (urllib loads lazily: ~0.2 s at app start-up)."""
    import urllib.request

    class ApiOnlyRedirect(urllib.request.HTTPRedirectHandler):
        def redirect_request(self, req, fp, code, msg, headers, newurl):
            if not _https_api(newurl):
                raise UpdaterError(f"refusing redirect to {urlsplit(newurl).hostname or 'unknown host'}")
            return super().redirect_request(req, fp, code, msg, headers, newurl)

    return ApiOnlyRedirect()


def fetch_latest(timeout: float = 5.0) -> Optional[dict]:
    """The latest published release as GitHub returns it, or None when there is none."""
    import urllib.error
    import urllib.request

    req = urllib.request.Request(LATEST_URL, headers={"Accept": "application/vnd.github+json", "User-Agent": _UA})
    try:
        with urllib.request.build_opener(_redirect_handler()).open(req, timeout=timeout) as resp:
            data = json.loads(resp.read(2_000_000).decode("utf-8", "replace"))
    except urllib.error.HTTPError as exc:
        if exc.code == 404:
            return None
        if exc.code in (403, 429):
            raise UpdaterError("GitHub rate limit reached; try again later") from exc
        raise UpdaterError(f"GitHub returned HTTP {exc.code}") from exc
    except (urllib.error.URLError, OSError, ValueError) as exc:
        raise UpdaterError(f"could not reach GitHub: {exc}") from exc
    return data if isinstance(data, dict) and data.get("tag_name") else None


def check(fetch: Optional[Callable[[], Optional[dict]]] = None, current: str = __version__) -> UpdateResult:
    release = (fetch or fetch_latest)()
    if release is None:
        return UpdateResult(current, None, "", False, f"PlumbGate {current}: no published release found on GitHub")
    tag = str(release["tag_name"])
    url = str(release.get("html_url") or f"https://github.com/{REPO}/releases")
    latest = tag.lstrip("vV")
    if is_newer(latest, current):
        return UpdateResult(current, latest, url, True,
                            f"PlumbGate {latest} is available (you have {current}): {url}")
    return UpdateResult(current, latest, url, False, f"PlumbGate {current} is up to date (latest release {tag})")
