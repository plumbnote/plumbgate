"""Compare two policies: rule changes and, optionally, decision changes over a tool-call log."""
from __future__ import annotations

import json
from dataclasses import dataclass, field
from typing import Any

from .batch import ToolCall
from .policy import Policy


@dataclass(frozen=True)
class RuleChange:
    kind: str  # "added" | "removed" | "changed"
    action: str
    match: dict[str, Any] | None
    old: dict[str, Any] | None
    new: dict[str, Any] | None


@dataclass(frozen=True)
class DecisionChange:
    line: int
    action: str
    params: dict[str, Any]
    old: str
    new: str


@dataclass
class PolicyDiff:
    rules: list[RuleChange] = field(default_factory=list)
    decisions: list[DecisionChange] = field(default_factory=list)
    reordered: bool = False

    @property
    def changed(self) -> bool:
        return bool(self.rules or self.decisions or self.reordered)


def _key(rule: dict[str, Any]) -> tuple[str, str]:
    return rule["action"], json.dumps(rule.get("match"), sort_keys=True, default=str)


def diff_policies(old: Policy, new: Policy, calls: list[ToolCall] | None = None) -> PolicyDiff:
    """Rules are keyed by (action, match); a changed decision or reason is a "changed" rule.

    Rule order matters for evaluation (first match wins), so a pure reorder is flagged too.
    With ``calls``, every call whose decision differs between the two policies is listed.
    """
    result = PolicyDiff()
    old_rules = {_key(r): r for r in old.rules}
    new_rules = {_key(r): r for r in new.rules}
    for key, rule in old_rules.items():
        other = new_rules.get(key)
        if other is None:
            result.rules.append(RuleChange("removed", rule["action"], rule.get("match"), rule, None))
        elif any(rule.get(k) != other.get(k) for k in ("decision", "reason", "params")):
            result.rules.append(RuleChange("changed", rule["action"], rule.get("match"), rule, other))
    for key, rule in new_rules.items():
        if key not in old_rules:
            result.rules.append(RuleChange("added", rule["action"], rule.get("match"), None, rule))
    shared = [k for k in old_rules if k in new_rules]
    result.reordered = shared != [k for k in new_rules if k in old_rules]
    for call in calls or []:
        before = old.evaluate(call.action, call.params).decision  # includes parameter validation
        after = new.evaluate(call.action, call.params).decision
        if before != after:
            result.decisions.append(DecisionChange(call.line, call.action, call.params, before, after))
    return result


def format_diff(result: PolicyDiff) -> str:
    """Human-readable, diff(1)-style summary."""
    lines: list[str] = []
    sign = {"added": "+", "removed": "-", "changed": "~"}
    for change in result.rules:
        match = f" match={json.dumps(change.match, sort_keys=True)}" if change.match else ""
        if change.kind == "changed":
            assert change.old is not None and change.new is not None
            detail = f"{change.old['decision']} -> {change.new['decision']}"
            if change.old["reason"] != change.new["reason"]:
                detail += f"  (reason: {change.old['reason']!r} -> {change.new['reason']!r})"
            if change.old.get("params") != change.new.get("params"):
                detail += "  (parameter constraints changed)"
        else:
            rule = change.new if change.kind == "added" else change.old
            assert rule is not None
            detail = rule["decision"]
        lines.append(f"{sign[change.kind]} {change.action}{match}  {detail}")
    if result.reordered:
        lines.append("~ rule order changed (first matching rule wins)")
    if result.decisions:
        lines.append("")
        lines.append(f"{len(result.decisions)} call(s) change decision:")
        for d in result.decisions:
            params = json.dumps(d.params, sort_keys=True, default=str)
            lines.append(f"  line {d.line}: {d.action} {params}  {d.old} -> {d.new}")
    return "\n".join(lines) if lines else "no differences"
