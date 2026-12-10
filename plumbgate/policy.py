"""Policy loading, validation, and evaluation."""
from __future__ import annotations

import json
import os
import re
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


_PRIMITIVES = (str, int, float, bool, type(None))
_PARAM_TYPES = {
    "string": lambda v: isinstance(v, str),
    "integer": lambda v: isinstance(v, int) and not isinstance(v, bool),
    "number": lambda v: isinstance(v, (int, float)) and not isinstance(v, bool) and v == v and abs(v) != float("inf"),
    "boolean": lambda v: isinstance(v, bool),
}
_PARAM_SPEC_KEYS = {"type", "enum", "min", "max", "max_length", "pattern", "required"}


def _same(a: Any, b: Any) -> bool:
    """Equality that never lets a bool pass for a number (in Python, True == 1)."""
    if isinstance(a, bool) or isinstance(b, bool):
        return a is b
    return a == b


def _is_number(v: Any) -> bool:
    return _PARAM_TYPES["number"](v)


def _param_schema_issues(schema: Any) -> list[tuple[str, str]]:
    """Validate a rule's ``params`` schema. Returns (sub-path, message) pairs."""
    if not isinstance(schema, dict):
        return [("", "'params' must be an object mapping parameter name to constraints")]
    issues: list[tuple[str, str]] = []
    for name, spec in schema.items():
        if not isinstance(spec, dict):
            issues.append((f".{name}", "constraints must be an object"))
            continue
        for key in spec:
            if key not in _PARAM_SPEC_KEYS:
                issues.append((f".{name}.{key}", f"unknown constraint: {key}"))
        if "type" in spec and spec["type"] not in _PARAM_TYPES:
            issues.append((f".{name}.type", f"'type' must be one of {sorted(_PARAM_TYPES)}"))
        if "enum" in spec and not (
            isinstance(spec["enum"], list) and spec["enum"] and all(isinstance(v, _PRIMITIVES) for v in spec["enum"])
        ):
            issues.append((f".{name}.enum", "'enum' must be a non-empty list of JSON primitives"))
        for key in ("min", "max"):
            if key in spec and not _is_number(spec[key]):
                issues.append((f".{name}.{key}", f"'{key}' must be a number"))
        if "max_length" in spec and not (_PARAM_TYPES["integer"](spec["max_length"]) and spec["max_length"] >= 0):
            issues.append((f".{name}.max_length", "'max_length' must be a non-negative integer"))
        if "pattern" in spec:
            try:
                re.compile(spec["pattern"])
            except (re.error, TypeError):
                issues.append((f".{name}.pattern", "'pattern' must be a valid regular expression"))
        if "required" in spec and not isinstance(spec["required"], bool):
            issues.append((f".{name}.required", "'required' must be true or false"))
    return issues


def _check_params(schema: dict[str, dict[str, Any]], params: dict[str, Any]) -> str | None:
    """Return why ``params`` violate ``schema``, or None when they are valid."""
    for name in params:
        if name not in schema:
            return f"unexpected parameter '{name}'"
    for name, spec in schema.items():
        if name not in params:
            if spec.get("required", True):
                return f"missing required parameter '{name}'"
            continue
        value = params[name]
        if "type" in spec and not _PARAM_TYPES[spec["type"]](value):
            return f"parameter '{name}' must be of type {spec['type']}"
        if "enum" in spec and not any(_same(value, allowed) for allowed in spec["enum"]):
            return f"parameter '{name}' is not one of the allowed values"
        if "min" in spec or "max" in spec:
            if not _is_number(value):
                return f"parameter '{name}' must be a number"
            if "min" in spec and value < spec["min"]:
                return f"parameter '{name}' is below the minimum {spec['min']}"
            if "max" in spec and value > spec["max"]:
                return f"parameter '{name}' is above the maximum {spec['max']}"
        if "max_length" in spec or "pattern" in spec:
            if not isinstance(value, str):
                return f"parameter '{name}' must be a string"
            if "max_length" in spec and len(value) > spec["max_length"]:
                return f"parameter '{name}' is longer than {spec['max_length']} characters"
            if "pattern" in spec and not re.fullmatch(spec["pattern"], value):
                return f"parameter '{name}' does not match the required pattern"
    return None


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
    allowed_rule_keys = {"action", "decision", "reason", "match", "params"}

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

        if rule.get("params") is not None:
            for sub, message in _param_schema_issues(rule["params"]):
                issues.append(ValidationIssue(path=f"{prefix}.params{sub}", message=message))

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

            allowed_rule_keys = {"action", "decision", "reason", "match", "params"}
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

            schema = rule.get("params")
            if schema is not None:
                for sub, message in _param_schema_issues(schema):
                    raise PolicyError(f"{source}: rule {idx}: params{sub}: {message}")

            normalized_rules.append({
                "action": action,
                "decision": decision,
                "reason": reason,
                "match": match,
                "params": schema,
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
            if rule.get("params") is not None:
                entry["params"] = rule["params"]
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
        """Evaluate an action against this policy.

        Deterministic: the result depends only on the policy, the action name and the
        parameter values. First matching rule wins; anything else is denied.
        """
        if params is None:
            params = {}
        if not isinstance(action, str) or not isinstance(params, dict):
            return Decision(
                action=str(action),
                decision=DENY,
                reason="malformed call: action must be a string and params an object",
                policy=self.name,
                rule_index=None,
            )

        for idx, rule in enumerate(self.rules):
            if rule["action"] != action:
                continue

            match = rule.get("match")
            if match and not all(_same(params.get(k), v) for k, v in match.items()):
                continue

            if rule.get("params") is not None:
                # The rule is selected; invalid parameters fail closed, they never fall through.
                problem = _check_params(rule["params"], params)
                if problem:
                    return Decision(
                        action=action,
                        decision=DENY,
                        reason=f"invalid parameters: {problem}",
                        policy=self.name,
                        rule_index=idx,
                    )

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

    def explain(self, action: str, params: dict[str, Any] | None = None) -> tuple[Decision, list[str], list[str]]:
        """Evaluate a call and say why: (decision, one line per rule considered, warnings).

        The decision is exactly ``evaluate``'s; the trace only describes it. Nothing is run or recorded.
        """
        decision = self.evaluate(action, params)
        params = params if isinstance(params, dict) else {}
        trace: list[str] = []
        for idx, rule in enumerate(self.rules):
            if rule["action"] != action:
                continue
            if idx == decision.rule_index:
                why = f" ({decision.reason})" if decision.reason else ""
                if decision.decision != rule["decision"]:  # selected, but the call breaks its params schema
                    why = f" instead of {rule['decision']}: the call breaks its 'params' schema{why}"
                trace.append(f"rule {idx}: selected -> {decision.decision}{why}")
                break
            match = rule.get("match") or {}
            missed = [f"{k}={v!r} (call has {params.get(k)!r})" for k, v in match.items() if not _same(params.get(k), v)]
            trace.append(f"rule {idx}: skipped, match does not fit: {', '.join(missed)}")
        if decision.rule_index is None:
            trace.append("no rule selected: default deny")

        warnings: list[str] = []
        if decision.decision == ALLOW and decision.rule_index is not None:
            rule = self.rules[decision.rule_index]
            if rule.get("params") is None:
                checked = sorted(rule.get("match") or {})
                scope = (f"only {', '.join(checked)} {'is' if len(checked) == 1 else 'are'} checked, any other "
                         "parameters are allowed") if checked else "any parameters and values are allowed"
                warnings.append(f"rule {decision.rule_index} allows '{action}' without a 'params' schema: {scope}")
            warnings.append("under `plumbgate run` the policy does not look at the command after --: "
                            "this allow runs whatever command the caller passes")
        return decision, trace, warnings

    def lint(self) -> list[str]:
        """Warn about rules that can never fire because an earlier rule always wins."""
        warnings: list[str] = []
        for later_idx, later in enumerate(self.rules):
            later_match = later.get("match") or {}
            for earlier_idx in range(later_idx):
                earlier = self.rules[earlier_idx]
                if earlier["action"] != later["action"]:
                    continue
                earlier_match = earlier.get("match") or {}
                if all(k in later_match and _same(later_match[k], v) for k, v in earlier_match.items()):
                    kind = "conflict" if earlier["decision"] != later["decision"] else "redundant"
                    warnings.append(
                        f"rule {later_idx} ({later['action']} -> {later['decision']}) is unreachable: "
                        f"rule {earlier_idx} ({earlier['decision']}) always matches first [{kind}]"
                    )
                    break
        return warnings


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


def load_named(path: str | Path) -> Policy:
    """Policy.load with a message that names the file when it is not JSON."""
    try:
        return Policy.load(path)
    except ValueError as e:  # JSONDecodeError, UnicodeDecodeError
        raise PolicyError(f"{path}: not valid JSON ({e})") from e


def run_tests(test_path: str | Path) -> list[CaseResult]:
    """Run decision tests from a JSON test file."""
    test_path = Path(test_path)
    with test_path.open("r", encoding="utf-8") as f:
        test_data = json.load(f)
    if not isinstance(test_data, dict):
        raise PolicyError(f"{test_path}: test file must be a JSON object with 'policy' and 'cases'")

    policy_file = test_data.get("policy")
    if not isinstance(policy_file, str):
        raise PolicyError(f"{test_path}: 'policy' must be a string (relative path to policy file)")

    policy = load_named((test_path.parent / policy_file).resolve())

    cases = test_data.get("cases")
    return run_cases(policy, cases, source=str(test_path))