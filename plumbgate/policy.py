"""Policy loading, validation, and evaluation."""
from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any


ALLOW = "allow"
REQUEST_APPROVAL = "request_approval"
DENY = "deny"
VALID_DECISIONS = {ALLOW, REQUEST_APPROVAL, DENY}
LEGACY_REQUEST_APPROVAL = "request approval"


class PolicyError(Exception):
    """Raised when a policy file is invalid."""
    pass


@dataclass(frozen=True)
class Decision:
    """Result of evaluating an action against a policy."""
    action: str
    decision: str
    reason: str
    policy: str
    rule_index: int | None

    def to_dict(self) -> dict[str, Any]:
        return {
            "action": self.action,
            "decision": self.decision,
            "reason": self.reason,
            "policy": self.policy,
            "rule_index": self.rule_index,
        }


class Policy:
    """A loaded and validated policy."""

    def __init__(
        self,
        name: str,
        default: str,
        rules: list[dict[str, Any]],
    ) -> None:
        self.name = name
        self.default = default
        self.rules = rules

    @classmethod
    def from_dict(cls, data: dict[str, Any], source: str = "<dict>") -> Policy:
        """Create a Policy from a dictionary, with full validation."""
        if not isinstance(data, dict):
            raise PolicyError(f"{source}: policy must be a JSON object")

        allowed_top_keys = {"name", "default", "rules"}
        for key in data:
            if key not in allowed_top_keys:
                raise PolicyError(f"{source}: unknown top-level key: {key}")

        name = data.get("name")
        if not isinstance(name, str) or not name:
            raise PolicyError(f"{source}: 'name' must be a non-empty string")

        default = data.get("default", DENY)
        if default not in VALID_DECISIONS:
            raise PolicyError(f"{source}: 'default' must be one of {sorted(VALID_DECISIONS)}; got {default!r}")
        if default != DENY:
            raise PolicyError(f"{source}: default-deny is a hard invariant; 'default' must be 'deny'")

        rules = data.get("rules")
        if not isinstance(rules, list):
            raise PolicyError(f"{source}: 'rules' must be a list")

        seen_actions = set()
        normalized_rules = []

        for idx, rule in enumerate(rules):
            if not isinstance(rule, dict):
                raise PolicyError(f"{source}: rule {idx}: must be an object")

            allowed_rule_keys = {"action", "decision", "reason", "match"}
            for key in rule:
                if key not in allowed_rule_keys:
                    raise PolicyError(f"{source}: rule {idx}: unknown key: {key}")

            action = rule.get("action")
            if not isinstance(action, str) or not action:
                raise PolicyError(f"{source}: rule {idx}: 'action' must be a non-empty string")
            rule_key = (action, json.dumps(rule.get("match"), sort_keys=True, default=str))
            if rule_key in seen_actions:
                raise PolicyError(f"{source}: rule {idx}: duplicate action: {action}")
            seen_actions.add(rule_key)

            decision = rule.get("decision")
            if decision == LEGACY_REQUEST_APPROVAL:
                decision = REQUEST_APPROVAL
            if decision not in VALID_DECISIONS:
                raise PolicyError(f"{source}: rule {idx}: 'decision' must be one of {sorted(VALID_DECISIONS)}; got {decision!r}")

            reason = rule.get("reason", "")
            if not isinstance(reason, str):
                raise PolicyError(f"{source}: rule {idx}: 'reason' must be a string")

            match = rule.get("match")
            if match is not None:
                if not isinstance(match, dict):
                    raise PolicyError(f"{source}: rule {idx}: 'match' must be an object")
                for k, v in match.items():
                    if not isinstance(k, str):
                        raise PolicyError(f"{source}: rule {idx}: match keys must be strings")
                    if not isinstance(v, (str, int, float, bool, type(None))):
                        raise PolicyError(f"{source}: rule {idx}: match values must be JSON primitives")

            normalized_rules.append({
                "action": action,
                "decision": decision,
                "reason": reason,
                "match": match,
            })

        return cls(name=name, default=default, rules=normalized_rules)

    @classmethod
    def load(cls, path: str | Path) -> Policy:
        """Load a policy from a JSON file."""
        path = Path(path)
        with path.open("r", encoding="utf-8") as f:
            data = json.load(f)
        return cls.from_dict(data, source=str(path))

    def evaluate(self, action: str, params: dict[str, Any] | None = None) -> Decision:
        """Evaluate an action against this policy."""
        params = params or {}

        for idx, rule in enumerate(self.rules):
            if rule["action"] != action:
                continue

            match = rule.get("match")
            if match:
                all_match = True
                for k, v in match.items():
                    if params.get(k) != v:
                        all_match = False
                        break
                if not all_match:
                    continue

            return Decision(
                action=action,
                decision=rule["decision"],
                reason=rule["reason"],
                policy=self.name,
                rule_index=idx,
            )

        return Decision(
            action=action,
            decision=DENY,
            reason="no rule for action (default deny)",
            policy=self.name,
            rule_index=None,
        )


@dataclass(frozen=True)
class CaseResult:
    """Result of running a single decision test case."""
    action: str
    params: dict[str, Any] | None
    expect: str
    actual: str
    passed: bool

    def to_dict(self) -> dict[str, Any]:
        return {
            "action": self.action,
            "params": self.params,
            "expect": self.expect,
            "actual": self.actual,
            "passed": self.passed,
        }


def run_tests(test_path: str | Path) -> list[CaseResult]:
    """Run decision tests from a JSON test file."""
    test_path = Path(test_path)
    with test_path.open("r", encoding="utf-8") as f:
        test_data = json.load(f)

    policy_file = test_data.get("policy")
    if not isinstance(policy_file, str):
        raise PolicyError(f"{test_path}: 'policy' must be a string (relative path to policy file)")

    policy_path = (test_path.parent / policy_file).resolve()
    policy = Policy.load(policy_path)

    cases = test_data.get("cases")
    if not isinstance(cases, list):
        raise PolicyError(f"{test_path}: 'cases' must be a list")

    results = []
    for case in cases:
        if not isinstance(case, dict):
            raise PolicyError(f"{test_path}: each case must be an object")

        action = case.get("action")
        if not isinstance(action, str) or not action:
            raise PolicyError(f"{test_path}: case 'action' must be a non-empty string")

        expect = case.get("expect")
        if expect == LEGACY_REQUEST_APPROVAL:
            expect = REQUEST_APPROVAL
        if expect not in VALID_DECISIONS:
            raise PolicyError(f"{test_path}: case 'expect' must be one of {sorted(VALID_DECISIONS)}")

        params = case.get("params")
        if params is not None and not isinstance(params, dict):
            raise PolicyError(f"{test_path}: case 'params' must be an object or omitted")

        decision = policy.evaluate(action, params)
        results.append(CaseResult(
            action=action,
            params=params,
            expect=expect,
            actual=decision.decision,
            passed=decision.decision == expect,
        ))

    return results