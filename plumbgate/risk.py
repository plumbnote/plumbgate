"""Pure heuristic risk assessment for agent actions and parameters."""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any


HIGH_RISK_KEYWORDS = (
    "delete",
    "drop",
    "exec",
    "admin",
    "transfer",
    "payment",
    "destroy",
    "wipe",
    "purge",
    "truncate",
    "sudo",
    "wire",
    "payout",
)

MEDIUM_RISK_KEYWORDS = (
    "refund",
    "remove",
    "revoke",
    "grant",
    "charge",
    "cancel",
    "reset",
    "overwrite",
    "modify",
    "update",
)

AMOUNT_PARAM_KEYS = {
    "amount",
    "total",
    "price",
    "value",
    "cost",
    "sum",
    "limit",
    "budget",
    "balance",
    "quantity",
    "qty",
    "count",
}

HIGH_AMOUNT_THRESHOLD = 1000.0
MEDIUM_AMOUNT_THRESHOLD = 100.0

WILDCARD_STRINGS = {"*", "**", "%", ".*", "all", "/*", ".."}
DANGEROUS_BOOL_KEYS = {"force", "recursive", "all", "cascade", "hard", "bypass"}

_TOKEN_RE = re.compile(r"[a-z0-9]+")


@dataclass(frozen=True)
class Risk:
    """Heuristic risk assessment for an action call."""

    level: str  # "low" | "medium" | "high"
    reasons: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "level": self.level,
            "reasons": list(self.reasons),
        }


def _bump(current: str, target: str) -> str:
    order = {"low": 0, "medium": 1, "high": 2}
    return target if order[target] > order[current] else current


def _walk_params(params: Any, prefix: str = "") -> list[tuple[str, Any]]:
    items: list[tuple[str, Any]] = []
    if isinstance(params, dict):
        for k, v in params.items():
            key_str = str(k)
            full_key = f"{prefix}.{key_str}" if prefix else key_str
            items.append((full_key, v))
            if isinstance(v, (dict, list)):
                items.extend(_walk_params(v, full_key))
    elif isinstance(params, list):
        for idx, v in enumerate(params):
            full_key = f"{prefix}[{idx}]"
            items.append((full_key, v))
            if isinstance(v, (dict, list)):
                items.extend(_walk_params(v, full_key))
    return items


def assess(action: str, params: dict[str, Any] | None = None) -> Risk:
    """Assess risk level ('low', 'medium', 'high') for an action and params."""
    level = "low"
    reasons: list[str] = []

    action_str = str(action or "")
    action_lower = action_str.lower()
    tokens = set(_TOKEN_RE.findall(action_lower))

    for kw in HIGH_RISK_KEYWORDS:
        if kw in tokens or kw in action_lower:
            level = _bump(level, "high")
            reasons.append(f"high-risk action keyword: {kw}")
            break

    if level != "high":
        for kw in MEDIUM_RISK_KEYWORDS:
            if kw in tokens or kw in action_lower:
                level = _bump(level, "medium")
                reasons.append(f"sensitive action keyword: {kw}")
                break

    if params and isinstance(params, dict):
        for key, value in _walk_params(params):
            leaf_key = key.rsplit(".", 1)[-1].split("[", 1)[0].lower()

            # Check numeric amounts (exclude booleans since bool is a subclass of int)
            if isinstance(value, (int, float)) and not isinstance(value, bool):
                abs_val = abs(float(value))
                is_amount_key = leaf_key in AMOUNT_PARAM_KEYS
                if abs_val >= HIGH_AMOUNT_THRESHOLD and (is_amount_key or abs_val >= 10000.0):
                    level = _bump(level, "high")
                    reasons.append(f"large numeric parameter '{key}': {value}")
                elif abs_val >= MEDIUM_AMOUNT_THRESHOLD and is_amount_key:
                    level = _bump(level, "medium")
                    reasons.append(f"elevated numeric parameter '{key}': {value}")

            # Check wildcard-ish strings
            elif isinstance(value, str):
                stripped = value.strip()
                lowered = stripped.lower()
                if (
                    stripped in WILDCARD_STRINGS
                    or lowered == "all"
                    or "*" in stripped
                    or ".." in stripped
                ):
                    level = _bump(level, "high")
                    reasons.append(f"wildcard or broad scope in '{key}': {stripped!r}")

            # Check dangerous boolean flags
            elif isinstance(value, bool) and value is True:
                if leaf_key in DANGEROUS_BOOL_KEYS:
                    level = _bump(level, "medium")
                    reasons.append(f"broad/force flag enabled: {key}=True")

    return Risk(level=level, reasons=reasons)
