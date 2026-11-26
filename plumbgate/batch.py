"""Batch policy simulation over JSONL tool-call logs (stdlib only, no side effects)."""
from __future__ import annotations

import csv
import json
from dataclasses import dataclass, field
from io import StringIO
from pathlib import Path
from typing import Any, TextIO

from plumbgate.policy import Policy
from plumbgate.risk import assess

DECISIONS = ("allow", "request_approval", "deny")
CSV_COLUMNS = ["line", "action", "params", "decision", "reason", "rule_index", "risk"]

_ACTION_KEYS = ("action", "tool", "tool_name", "name", "function")
_PARAM_KEYS = ("params", "arguments", "args", "input", "parameters")


@dataclass(frozen=True)
class ToolCall:
    line: int
    action: str
    params: dict[str, Any]


@dataclass(frozen=True)
class BatchRow:
    line: int
    action: str
    params: dict[str, Any]
    decision: str
    reason: str
    rule_index: int | None
    risk: str


@dataclass
class BatchResult:
    rows: list[BatchRow] = field(default_factory=list)
    skipped: list[tuple[int, str]] = field(default_factory=list)

    @property
    def counts(self) -> dict[str, int]:
        counts = {d: 0 for d in DECISIONS}
        for row in self.rows:
            counts[row.decision] = counts.get(row.decision, 0) + 1
        return counts

    def by_action(self) -> dict[str, dict[str, int]]:
        table: dict[str, dict[str, int]] = {}
        for row in self.rows:
            entry = table.setdefault(row.action, {d: 0 for d in DECISIONS})
            entry[row.decision] = entry.get(row.decision, 0) + 1
        return table


def parse_tool_calls(text: str) -> tuple[list[ToolCall], list[tuple[int, str]]]:
    """Parse JSONL. Accepts ``action``/``tool``/``name`` with ``params``/``arguments``/``args``.

    Returns (calls, skipped) where skipped is a list of (line number, reason).
    Blank lines are ignored. Nothing is executed.
    """
    calls: list[ToolCall] = []
    skipped: list[tuple[int, str]] = []
    for number, raw in enumerate(text.splitlines(), 1):
        line = raw.strip()
        if not line:
            continue
        try:
            entry = json.loads(line)
        except json.JSONDecodeError:
            skipped.append((number, "not valid JSON"))
            continue
        if not isinstance(entry, dict):
            skipped.append((number, "not a JSON object"))
            continue
        action = next((entry[k] for k in _ACTION_KEYS if isinstance(entry.get(k), str) and entry[k].strip()), None)
        if action is None:
            skipped.append((number, "no action/tool name"))
            continue
        params: Any = next((entry[k] for k in _PARAM_KEYS if k in entry), {})
        if isinstance(params, str):
            try:
                params = json.loads(params)
            except json.JSONDecodeError:
                skipped.append((number, "params is not a JSON object"))
                continue
        if params is None:
            params = {}
        if not isinstance(params, dict):
            skipped.append((number, "params is not a JSON object"))
            continue
        calls.append(ToolCall(number, action.strip(), params))
    return calls, skipped


def load_tool_calls(path: str | Path) -> tuple[list[ToolCall], list[tuple[int, str]]]:
    return parse_tool_calls(Path(path).read_text(encoding="utf-8"))


def simulate_batch(
    policy: Policy,
    calls: list[ToolCall],
    skipped: list[tuple[int, str]] | None = None,
) -> BatchResult:
    """Evaluate every call against ``policy``. Pure: no queue, audit, or tool is touched."""
    result = BatchResult(skipped=list(skipped or []))
    for call in calls:
        decision = policy.evaluate(call.action, call.params)
        result.rows.append(
            BatchRow(
                line=call.line,
                action=call.action,
                params=call.params,
                decision=decision.decision,
                reason=decision.reason or "",
                rule_index=decision.rule_index,
                risk=assess(call.action, call.params).level,
            )
        )
    return result


def export_batch_csv(result: BatchResult, out: str | Path | TextIO | None = None) -> str:
    """Write the per-call results as CSV (formula-leading cells are neutralised)."""
    buf = StringIO()
    writer = csv.writer(buf)
    writer.writerow(CSV_COLUMNS)
    for row in result.rows:
        writer.writerow(
            [
                row.line,
                _safe(row.action),
                _safe(json.dumps(row.params, separators=(",", ":"), default=str)),
                row.decision,
                _safe(row.reason),
                "" if row.rule_index is None else row.rule_index,
                row.risk,
            ]
        )
    text = buf.getvalue()
    if isinstance(out, (str, Path)):
        Path(out).parent.mkdir(parents=True, exist_ok=True)
        with open(out, "w", encoding="utf-8", newline="") as handle:
            handle.write(text)
    elif out is not None:
        out.write(text)
    return text


def _safe(value: str) -> str:
    """Prefix cells that spreadsheets would treat as formulas."""
    return "'" + value if value[:1] in ("=", "+", "-", "@") else value
