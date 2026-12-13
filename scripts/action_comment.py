"""Post or update one PlumbGate results comment on the current pull request (used by action.yml).

    python action_comment.py REPORT_MD [KEY]

Reads GITHUB_EVENT_PATH, GITHUB_REPOSITORY and GITHUB_TOKEN. Needs `pull-requests: write`; on
pull requests from forks the token is read-only, so it prints a warning and exits 0 instead of
failing the job. Only api.github.com is contacted. Stdlib only.
"""
from __future__ import annotations

import json
import os
import re
import sys
import urllib.error
import urllib.request
from typing import Any, Callable

API = "https://api.github.com"
Request = Callable[[str, str, Any], tuple[int, Any]]  # (method, url, json body) -> (status, json)


def marker(key: str) -> str:
    return f"<!-- plumbgate-report:{re.sub(r'[^A-Za-z0-9_.-]', '_', key)} -->"


def github_request(token: str) -> Request:
    headers = {"Authorization": f"Bearer {token}", "Accept": "application/vnd.github+json",
               "X-GitHub-Api-Version": "2022-11-28", "User-Agent": "plumbgate-action",
               "Content-Type": "application/json"}

    def request(method: str, url: str, body: Any = None) -> tuple[int, Any]:
        data = json.dumps(body).encode() if body is not None else None
        try:
            with urllib.request.urlopen(urllib.request.Request(url, data, headers, method=method), timeout=30) as r:
                return r.status, json.loads(r.read() or b"null")
        except urllib.error.HTTPError as e:
            return e.code, None

    return request


def upsert_comment(request: Request, repo: str, number: int, body: str, key: str = "default") -> tuple[bool, int, bool]:
    """Edit the comment that starts with this key's marker, or post a new one. (ok, status, updated)."""
    tag = marker(key)
    text = f"{tag}\n{body}"[:65000]
    existing = None
    for page in range(1, 11):
        status, comments = request("GET", f"{API}/repos/{repo}/issues/{number}/comments?per_page=100&page={page}", None)
        if status != 200:
            return False, status, False
        existing = next((c for c in comments if str(c.get("body", "")).startswith(tag)), None)
        if existing or len(comments) < 100:
            break
    if existing:
        status, _ = request("PATCH", f"{API}/repos/{repo}/issues/comments/{existing['id']}", {"body": text})
    else:
        status, _ = request("POST", f"{API}/repos/{repo}/issues/{number}/comments", {"body": text})
    return 200 <= status < 300, status, existing is not None


def main(argv: list[str]) -> int:
    report, key = argv[0], (argv[1] if len(argv) > 1 else "default")
    try:
        with open(os.environ["GITHUB_EVENT_PATH"], encoding="utf-8") as f:
            number = (json.load(f).get("pull_request") or {}).get("number")
        if not number:
            print("PlumbGate: not a pull request event; skipping the comment.")
            return 0
        with open(report, encoding="utf-8") as f:
            body = f.read()
        ok, status, updated = upsert_comment(github_request(os.environ.get("GITHUB_TOKEN", "")),
                                             os.environ["GITHUB_REPOSITORY"], number, body, key)
        if ok:
            print(f"PlumbGate: {'updated' if updated else 'posted'} the results comment on #{number}.")
        else:
            print(f"::warning title=PlumbGate::Could not comment on the pull request (HTTP {status}). "
                  'Grant "pull-requests: write", or ignore this on pull requests from forks.')
    except (OSError, ValueError, KeyError) as e:
        print(f"::warning title=PlumbGate::Could not comment on the pull request: {e}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
