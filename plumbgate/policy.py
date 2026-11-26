"""Policy loading, validation, and evaluation."""
from __future__ import annotations

import json
import os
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
class ValidationIssue:
    """A single validation issue in a policy dictionary."""
    path: str
    message: str

    def to_dict(self) -> dict[str, str]:
        return {"path": self.path, "message": self.message}


def validate_policy_dict(data: Any) -> list[ValidationIssue]:
    """Validate a policy dictionary without raising.

    Applies the same rules as Policy.from_dict, including the default-deny
    invariant. Suitable for live editor feedback.
    """
    issues: list[ValidationIssue] = []
    if not isinstance(data, dict):
        issues.append(ValidationIssue(path="$", message="policy must be a JSON object"))
        return issues

    allowed_top_keys = {"name", "default", "rules"}
    for key in data:
        if key not in allowed_top_keys:
            issues.append(ValidationIssue(path=f"$.{key}", message=f"unknown top-level key: {key}"))

    name = data.get("name")
    if not isinstance(name, str) or not name:
        issues.append(ValidationIssue(path="$.name", message="'name' must be a non-empty string"))

    default = data.get("default", DENY)
    if default not in VALID_DECISIONS:
        issues.append(
            ValidationIssue(
                path="$.default",
                message=f"'default' must be one of {sorted(VALID_DECISIONS)}; got {default!r}",
            )
        )
    elif default != DENY:
        issues.append(
            ValidationIssue(
                path="$.default",
                message="default-deny is a hard invariant; 'default' must be 'deny'",
            )
        )

    rules = data.get("rules")
    if not isinstance(rules, list):
        issues.append(ValidationIssue(path="$.rules", message="'rules' must be a list"))
        return issues

    seen_actions: set[tuple[str, str]] = set()
    allowed_rule_keys = {"action", "decision", "reason", "match"}

    for idx, rule in enumerate(rules):
        prefix = f"$.rules[{idx}]"
        if not isinstance(rule, dict):
            issues.append(ValidationIssue(path=prefix, message="must be an object"))
            continue

        for key in rule:
            if key not in allowed_rule_keys:
                issues.append(ValidationIssue(path=f"{prefix}.{key}", message=f"unknown key: {key}"))

        action = rule.get("action")
        if not isinstance(action, str) or not action:
            issues.append(ValidationIssue(path=f"{prefix}.action", message="'action' must be a non-empty string"))
        else:
            try:
                match_sig = json.dumps(rule.get("match"), sort_keys=True, default=str)
            except TypeError:
                match_sig = repr(rule.get("match"))
            rule_key = (action, match_sig)
            if rule_key in seen_actions:
                issues.append(ValidationIssue(path=f"{prefix}.action", message=f"duplicate action: {action}"))
            else:
                seen_actions.add(rule_key)

        decision = rule.get("decision")
        if decision == LEGACY_REQUEST_APPROVAL:
            decision = REQUEST_APPROVAL
        if decision not in VALID_DECISIONS:
            issues.append(
                ValidationIssue(
                    path=f"{prefix}.decision",
                    message=f"'decision' must be one of {sorted(VALID_DECISIONS)}; got {decision!r}",
                )
            )

        reason = rule.get("reason", "")
        if not isinstance(reason, str):
            issues.append(ValidationIssue(path=f"{prefix}.reason", message="'reason' must be a string"))

        match = rule.get("match")
        if match is not None:
            if not isinstance(match, dict):
                issues.append(ValidationIssue(path=f"{prefix}.match", message="'match' must be an object"))
            else:
                for k, v in match.items():
                    if not isinstance(k, str):
                        issues.append(ValidationIssue(path=f"{prefix}.match", message="match keys must be strings"))
                    elif not isinstance(v, (str, int, float, bool, type(None))):
                        issues.append(
                            ValidationIssue(
                                path=f"{prefix}.match.{k}",
                                message="match values must be JSON primitives",
                            )
                        )

    return issues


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
            try:
                match_sig = json.dumps(rule.get("match"), sort_keys=True, default=str)
            except TypeError:
                match_sig = repr(rule.get("match"))
            rule_key = (action, match_sig)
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

    def to_dict(self) -> dict[str, Any]:
        """Serialize this policy to a JSON-compatible dictionary."""
        serialized_rules: list[dict[str, Any]] = []
        for rule in self.rules:
            entry: dict[str, Any] = {
                "action": rule["action"],
                "decision": rule["decision"],
            }
            if rule.get("reason"):
                entry["reason"] = rule["reason"]
            if rule.get("match") is not None:
                entry["match"] = dict(rule["match"])
            serialized_rules.append(entry)
        return {
            "name": self.name,
            "default": self.default,
            "rules": serialized_rules,
        }

    def save(self, path: str | Path) -> None:
        """Atomically save this policy to a JSON file."""
        target = Path(path)
        target.parent.mkdir(parents=True, exist_ok=True)
        temp_path = target.with_suffix(target.suffix + ".tmp")
        with temp_path.open("w", encoding="utf-8") as f:
            json.dump(self.to_dict(), f, indent=2)
            f.write("\n")
            f.flush()
            os.fsync(f.fileno())
        os.replace(temp_path, target)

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


def run_cases(
    policy: Policy,
    cases: list[dict[str, Any]],
    source: str = "<cases>",
) -> list[CaseResult]:
    """Run decision test cases against an in-memory Policy."""
    if not isinstance(cases, list):
        raise PolicyError(f"{source}: 'cases' must be a list")

    results: list[CaseResult] = []
    for case in cases:
        if not isinstance(case, dict):
            raise PolicyError(f"{source}: each case must be an object")

        action = case.get("action")
        if not isinstance(action, str) or not action:
            raise PolicyError(f"{source}: case 'action' must be a non-empty string")

        expect = case.get("expect")
        if expect == LEGACY_REQUEST_APPROVAL:
            expect = REQUEST_APPROVAL
        if expect not in VALID_DECISIONS:
            raise PolicyError(f"{source}: case 'expect' must be one of {sorted(VALID_DECISIONS)}")

        params = case.get("params")
        if params is not None and not isinstance(params, dict):
            raise PolicyError(f"{source}: case 'params' must be an object or omitted")

        decision = policy.evaluate(action, params)
        results.append(CaseResult(
            action=action,
            params=params,
            expect=expect,
            actual=decision.decision,
            passed=decision.decision == expect,
        ))

    return results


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
    return run_cases(policy, cases, source=str(test_path))