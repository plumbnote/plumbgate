"""Append-only audit log with query and export capabilities."""
from __future__ import annotations

import csv
import json
import os
import sys
from dataclasses import dataclass, field
from datetime import datetime, timezone
from hashlib import sha256
from io import StringIO
from pathlib import Path
from typing import Any, Iterable, TextIO

from ._lock import file_lock

GENESIS = "0" * 64


def _entry_hash(entry: dict[str, Any]) -> str:
    """SHA-256 over the canonical JSON of an entry without its own ``hash`` field."""
    body = {k: v for k, v in entry.items() if k != "hash"}
    return sha256(json.dumps(body, sort_keys=True, separators=(",", ":")).encode("utf-8")).hexdigest()


@dataclass
class AuditVerification:
    """Result of AuditLog.verify()."""
    entries: int = 0
    chained: int = 0
    legacy: int = 0  # entries written before hash chaining existed (cannot be verified)
    head: str = GENESIS  # hash of the last chained entry; store it elsewhere to detect tail truncation
    problems: list[str] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return not self.problems


CSV_COLUMNS = [
    "ts",
    "event",
    "action",
    "decision",
    "policy",
    "request_id",
    "reviewer",
    "outcome",
    "reason",
]


EXPORT_FORMATS = ("jsonl", "json", "csv", "md")


def csv_safe(value: Any) -> Any:
    """Neutralise cells a spreadsheet would run as a formula (CWE-1236): prefix them with '."""
    if isinstance(value, str) and value[:1] in ("=", "+", "-", "@", "\t", "\r"):
        return "'" + value
    return value


def _md_cell(value: Any) -> str:
    if value is None:
        return ""
    if not isinstance(value, str):
        value = json.dumps(value, separators=(",", ":"), default=str)
    return " ".join(value.split()).replace("\\", "\\\\").replace("|", "\\|")


def _markdown_table(entries: list[dict[str, Any]]) -> str:
    """Render entries as a GitHub-flavoured Markdown report (pipes and newlines escaped)."""
    columns = CSV_COLUMNS + ["params"]
    lines = [
        "# PlumbGate audit log",
        "",
        f"{len(entries)} entr{'y' if len(entries) == 1 else 'ies'}.",
        "",
        "| " + " | ".join(columns) + " |",
        "| " + " | ".join("---" for _ in columns) + " |",
    ]
    for e in entries:
        cells = [_md_cell(e.get(col, "")) for col in CSV_COLUMNS]
        cells.append(_md_cell(e["params"]) if "params" in e else "")
        lines.append("| " + " | ".join(cells) + " |")
    return "\n".join(lines) + "\n"


def _utc_now_iso() -> str:
    """Current UTC time as ISO-8601 with 'Z' suffix."""
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


def _parse_ts(value: str | datetime | None) -> datetime | None:
    """Parse an ISO-8601 timestamp or datetime into a UTC-aware datetime."""
    if value is None:
        return None
    if isinstance(value, datetime):
        if value.tzinfo is None:
            return value.replace(tzinfo=timezone.utc)
        return value.astimezone(timezone.utc)
    if isinstance(value, str):
        s = value.strip()
        if not s:
            return None
        if s.endswith("Z"):
            s = s[:-1] + "+00:00"
        try:
            dt = datetime.fromisoformat(s)
        except ValueError:
            return None
        if dt.tzinfo is None:
            return dt.replace(tzinfo=timezone.utc)
        return dt.astimezone(timezone.utc)
    return None


def _normalize_filter_set(values: str | Iterable[str] | None) -> set[str] | None:
    if values is None:
        return None
    if isinstance(values, str):
        return {values}
    result = {v for v in values if v}
    return result if result else None


def export_entries(
    entries: list[dict[str, Any]],
    fmt: str = "jsonl",
    out: str | Path | TextIO | None = None,
) -> str:
    """Export a list of audit entry dicts in jsonl, json, or csv format.

    Writes to `out` (file path, file-like object, or sys.stdout if None)
    and returns the formatted string.
    """
    if fmt not in EXPORT_FORMATS:
        raise ValueError(f"unknown format: {fmt}")

    if fmt == "md":
        output = _markdown_table(entries)
    elif fmt == "jsonl":
        output = "\n".join(json.dumps(e, separators=(",", ":")) for e in entries)
    elif fmt == "json":
        output = json.dumps(entries, separators=(",", ":"))
    else:  # csv
        rows = []
        for e in entries:
            row = {col: csv_safe(e.get(col, "")) for col in CSV_COLUMNS}
            row["params"] = csv_safe(json.dumps(e["params"], separators=(",", ":"))) if "params" in e else ""
            rows.append(row)
        buf = StringIO()
        writer = csv.DictWriter(buf, fieldnames=CSV_COLUMNS + ["params"])
        writer.writeheader()
        writer.writerows(rows)
        output = buf.getvalue()

    target: Any = sys.stdout if out is None else out
    if isinstance(target, (str, Path)):
        Path(target).parent.mkdir(parents=True, exist_ok=True)
        with open(target, "w", encoding="utf-8") as f:
            f.write(output)
    else:
        target.write(output)

    return output


class AuditLog:
    """Append-only JSON Lines audit log."""

    def __init__(self, path: str | Path) -> None:
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)

    def mtime(self) -> float:
        """Return the backing file modification time, or 0.0 if unavailable."""
        try:
            return self.path.stat().st_mtime
        except OSError:
            return 0.0

    def record(self, event: str, **fields: Any) -> None:
        """Append an audit event, chained to the previous one by hash.

        Each entry stores ``prev`` (the previous entry's hash) and its own ``hash``, so an
        edited, inserted, reordered or removed entry is detected by ``verify()``.
        """
        entry: dict[str, Any] = {"ts": _utc_now_iso(), "event": event}
        entry.update(fields)
        with file_lock(self.path):
            prev, ends_clean = self._tail()
            entry["prev"] = prev
            # Round-trip first so the hash covers exactly what a reader will parse back.
            entry = json.loads(json.dumps(entry, default=str))
            entry["hash"] = _entry_hash(entry)
            line = json.dumps(entry, separators=(",", ":"))
            with self.path.open("ab") as f:
                if not ends_clean:
                    f.write(b"\n")  # a crash left a partial line; keep this entry on its own line
                f.write(line.encode("utf-8") + b"\n")
                f.flush()
                os.fsync(f.fileno())

    def _tail(self) -> tuple[str, bool]:
        """Return (hash of the last chained entry, whether the file ends with a newline)."""
        try:
            size = self.path.stat().st_size
        except OSError:
            return GENESIS, True
        if size == 0:
            return GENESIS, True
        with self.path.open("rb") as f:
            for chunk in (65536, size):  # usually the tail is enough; fall back to the whole file
                f.seek(max(0, size - chunk))
                data = f.read()
                for raw in reversed(data.splitlines()):
                    try:
                        entry = json.loads(raw.decode("utf-8"))
                    except ValueError:
                        continue
                    if isinstance(entry, dict) and isinstance(entry.get("hash"), str):
                        return entry["hash"], data.endswith(b"\n")
        return GENESIS, data.endswith(b"\n")

    def verify(self, allow_legacy: bool = False) -> AuditVerification:
        """Check the hash chain. Reports malformed lines, edited entries, broken links and
        entries without a hash.

        ``allow_legacy`` accepts unhashed entries *before the first chained entry* (a log
        started by a pre-1.2 version). They cannot be verified, and an entry inserted at
        the top looks the same, so this is opt-in.

        Removing entries from the *end* of the file cannot be detected from the file alone;
        compare ``head`` with a copy kept elsewhere for that.
        """
        result = AuditVerification()
        if not self.path.exists():
            return result
        try:
            with file_lock(self.path):  # never read a line that is still being appended
                lines = self.path.read_bytes().splitlines()
        except OSError as e:
            result.problems.append(f"cannot read {self.path}: {e}")
            return result
        chain_started = False
        first_legacy = 0
        for line_num, raw in enumerate(lines, 1):
            if not raw.strip():
                continue
            try:
                entry = json.loads(raw.decode("utf-8"))
            except ValueError:
                entry = None
            if not isinstance(entry, dict):
                result.problems.append(f"line {line_num}: malformed (partial write or tampering)")
                continue
            result.entries += 1
            if "hash" not in entry:
                if chain_started:
                    result.problems.append(f"line {line_num}: entry without hash inside the chain")
                else:
                    result.legacy += 1
                    first_legacy = first_legacy or line_num
                continue
            chain_started = True
            result.chained += 1
            if entry.get("prev") != result.head:
                result.problems.append(f"line {line_num}: chain broken (entries removed, inserted or reordered before it)")
            if entry["hash"] != _entry_hash(entry):
                result.problems.append(f"line {line_num}: entry was modified (hash mismatch)")
            if isinstance(entry["hash"], str):
                result.head = entry["hash"]
        if result.legacy and not allow_legacy:
            result.problems.insert(0, (
                f"line {first_legacy}: entry without hash ({result.legacy} before the first chained entry: "
                "inserted, or written by a pre-1.2 version; accept pre-1.2 entries with --allow-legacy)"
            ))
        return result

    def _read_entries(self, warn: bool = False) -> tuple[list[dict[str, Any]], int]:
        malformed = 0
        entries: list[dict[str, Any]] = []
        if not self.path.exists():
            return entries, malformed
        try:
            lines = self.path.read_text(encoding="utf-8").splitlines()
        except OSError:
            return entries, malformed
        for line_num, line in enumerate(lines, 1):
            line = line.strip()
            if not line:
                continue
            try:
                entry = json.loads(line)
            except json.JSONDecodeError:
                entry = None
            if isinstance(entry, dict):
                entries.append(entry)
            else:
                malformed += 1
                if warn:
                    print(f"Warning: malformed line {line_num} skipped", file=sys.stderr)
        return entries, malformed

    def query(
        self,
        text: str | None = None,
        events: str | Iterable[str] | None = None,
        decisions: str | Iterable[str] | None = None,
        since: str | datetime | None = None,
        until: str | datetime | None = None,
        reviewer: str | None = None,
        limit: int | None = None,
        newest_first: bool = True,
    ) -> list[dict[str, Any]]:
        """Query audit log entries with optional filters."""
        entries, _ = self._read_entries(warn=False)

        event_set = _normalize_filter_set(events)
        decision_set = _normalize_filter_set(decisions)
        since_dt = _parse_ts(since)
        until_dt = _parse_ts(until)
        text_lower = text.strip().lower() if isinstance(text, str) and text.strip() else None
        reviewer_lower = reviewer.strip().lower() if isinstance(reviewer, str) and reviewer.strip() else None

        filtered: list[dict[str, Any]] = []
        for entry in entries:
            if event_set is not None and entry.get("event") not in event_set:
                continue
            if decision_set is not None and entry.get("decision") not in decision_set:
                continue
            if reviewer_lower is not None:
                entry_rev = entry.get("reviewer")
                if not isinstance(entry_rev, str) or reviewer_lower not in entry_rev.lower():
                    continue
            if since_dt is not None or until_dt is not None:
                entry_dt = _parse_ts(entry.get("ts"))
                if entry_dt is None:
                    continue
                if since_dt is not None and entry_dt < since_dt:
                    continue
                if until_dt is not None and entry_dt > until_dt:
                    continue
            if text_lower is not None:
                haystack = json.dumps(entry, separators=(",", ":"), default=str).lower()
                if text_lower not in haystack:
                    continue
            filtered.append(entry)

        if newest_first:
            filtered.reverse()

        if limit is not None and limit >= 0:
            filtered = filtered[:limit]

        return filtered

    export_entries = staticmethod(export_entries)

    def export(
        self,
        fmt: str = "jsonl",
        out: str | Path | TextIO | None = None,
    ) -> int:
        """Export audit log in specified format.

        Returns:
            Number of malformed lines skipped.
        """
        if fmt not in EXPORT_FORMATS:
            raise ValueError(f"unknown format: {fmt}")

        entries, malformed = self._read_entries(warn=True)
        export_entries(entries, fmt=fmt, out=out)
        return malformed
