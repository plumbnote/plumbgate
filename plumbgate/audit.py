"""Append-only audit log with export capabilities."""
from __future__ import annotations

import csv
import json
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, TextIO


def _utc_now_iso() -> str:
    """Current UTC time as ISO-8601 with 'Z' suffix."""
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


class AuditLog:
    """Append-only JSON Lines audit log."""

    def __init__(self, path: str | Path) -> None:
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)

    def record(self, event: str, **fields: Any) -> None:
        """Append an audit event."""
        entry = {"ts": _utc_now_iso(), "event": event}
        entry.update(fields)
        line = json.dumps(entry, separators=(",", ":"))
        with self.path.open("a", encoding="utf-8") as f:
            f.write(line + "\n")

    def export(
        self,
        fmt: str = "jsonl",
        out: str | Path | TextIO | None = None,
    ) -> int:
        """Export audit log in specified format.

        Returns:
            Number of malformed lines skipped.
        """
        if fmt not in {"jsonl", "json", "csv"}:
            raise ValueError(f"unknown format: {fmt}")

        malformed = 0
        entries = []

        lines = self.path.read_text(encoding="utf-8").splitlines() if self.path.exists() else []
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
                print(f"Warning: malformed line {line_num} skipped", file=sys.stderr)

        if fmt == "jsonl":
            output = "\n".join(json.dumps(e, separators=(",", ":")) for e in entries)
        elif fmt == "json":
            output = json.dumps(entries, separators=(",", ":"))
        else:  # csv
            # Fixed columns
            columns = ["ts", "event", "action", "decision", "policy", "request_id", "reviewer", "outcome", "reason"]
            rows = []
            for e in entries:
                row = {col: e.get(col, "") for col in columns}
                # params as JSON string
                if "params" in e:
                    row["params"] = json.dumps(e["params"], separators=(",", ":"))
                else:
                    row["params"] = ""
                rows.append(row)
            from io import StringIO
            buf = StringIO()
            writer = csv.DictWriter(buf, fieldnames=columns + ["params"])
            writer.writeheader()
            writer.writerows(rows)
            output = buf.getvalue()

        if out is None:
            out = sys.stdout
        if isinstance(out, (str, Path)):
            with open(out, "w", encoding="utf-8") as f:
                f.write(output)
        else:
            out.write(output)

        return malformed