"""Tests for policy module."""
from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from plumbgate.policy import (
    ALLOW,
    DENY,
    REQUEST_APPROVAL,
    CaseResult,
    Policy,
    PolicyError,
    run_tests,
)


class TestPolicyValidation(unittest.TestCase):
    """Test policy loading and validation."""

    def test_valid_policy(self):
        policy = Policy.from_dict({
            "name": "test",
            "default": "deny",
            "rules": [
                {"action": "foo", "decision": "allow"},
                {"action": "bar", "decision": "request_approval", "reason": "needs review"},
            ],
        })
        self.assertEqual(policy.name, "test")
        self.assertEqual(policy.default, DENY)
        self.assertEqual(len(policy.rules), 2)

    def test_default_deny_invariant(self):
        with self.assertRaises(PolicyError) as cm:
            Policy.from_dict({"name": "test", "default": "allow", "rules": []})
        self.assertIn("default-deny", str(cm.exception))

    def test_missing_default_defaults_to_deny(self):
        policy = Policy.from_dict({"name": "test", "rules": []})
        self.assertEqual(policy.default, DENY)

    def test_unknown_top_level_key(self):
        with self.assertRaises(PolicyError) as cm:
            Policy.from_dict({"name": "test", "default": "deny", "rules": [], "extra": 1})
        self.assertIn("unknown top-level key", str(cm.exception))

    def test_invalid_decision(self):
        with self.assertRaises(PolicyError) as cm:
            Policy.from_dict({"name": "test", "default": "deny", "rules": [{"action": "foo", "decision": "maybe"}]})
        self.assertIn("must be one of", str(cm.exception))

    def test_legacy_request_approval_normalized(self):
        policy = Policy.from_dict({
            "name": "test",
            "default": "deny",
            "rules": [{"action": "foo", "decision": "request approval"}],
        })
        self.assertEqual(policy.rules[0]["decision"], REQUEST_APPROVAL)

    def test_duplicate_action_rejected(self):
        with self.assertRaises(PolicyError) as cm:
            Policy.from_dict({
                "name": "test",
                "default": "deny",
                "rules": [{"action": "foo", "decision": "allow"}, {"action": "foo", "decision": "deny"}],
            })
        self.assertIn("duplicate action", str(cm.exception))

    def test_empty_action_rejected(self):
        with self.assertRaises(PolicyError) as cm:
            Policy.from_dict({"name": "test", "default": "deny", "rules": [{"action": "", "decision": "allow"}]})
        self.assertIn("non-empty string", str(cm.exception))

    def test_unknown_rule_key(self):
        with self.assertRaises(PolicyError) as cm:
            Policy.from_dict({"name": "test", "default": "deny", "rules": [{"action": "foo", "decision": "allow", "extra": 1}]})
        self.assertIn("unknown key", str(cm.exception))

    def test_match_rule_validation(self):
        # Valid match
        policy = Policy.from_dict({
            "name": "test",
            "default": "deny",
            "rules": [{"action": "foo", "decision": "allow", "match": {"currency": "EUR"}}],
        })
        self.assertEqual(policy.rules[0]["match"], {"currency": "EUR"})

    def test_match_invalid_value_type(self):
        with self.assertRaises(PolicyError) as cm:
            Policy.from_dict({
                "name": "test",
                "default": "deny",
                "rules": [{"action": "foo", "decision": "allow", "match": {"currency": ["EUR"]}}],
            })
        self.assertIn("match values must be JSON primitives", str(cm.exception))


class TestPolicyEvaluation(unittest.TestCase):
    """Test policy evaluation logic."""

    def setUp(self):
        self.policy = Policy.from_dict({
            "name": "test",
            "default": "deny",
            "rules": [
                {"action": "read_order", "decision": "allow"},
                {"action": "refund_order", "decision": "request_approval", "reason": "refunds need review"},
                {"action": "refund_eur", "decision": "allow", "match": {"currency": "EUR"}},
            ],
        })

    def test_allowed_action(self):
        decision = self.policy.evaluate("read_order")
        self.assertEqual(decision.decision, ALLOW)
        self.assertEqual(decision.rule_index, 0)

    def test_approval_required(self):
        decision = self.policy.evaluate("refund_order")
        self.assertEqual(decision.decision, REQUEST_APPROVAL)
        self.assertEqual(decision.reason, "refunds need review")
        self.assertEqual(decision.rule_index, 1)

    def test_explicit_deny(self):
        # No explicit deny rule, but unlisted action should deny
        decision = self.policy.evaluate("delete_order")
        self.assertEqual(decision.decision, DENY)
        self.assertEqual(decision.reason, "no rule for action (default deny)")
        self.assertIsNone(decision.rule_index)

    def test_match_rule_applies(self):
        decision = self.policy.evaluate("refund_eur", {"currency": "EUR"})
        self.assertEqual(decision.decision, ALLOW)
        self.assertEqual(decision.rule_index, 2)

    def test_match_rule_does_not_apply(self):
        decision = self.policy.evaluate("refund_eur", {"currency": "USD"})
        self.assertEqual(decision.decision, DENY)
        self.assertIsNone(decision.rule_index)

    def test_first_matching_rule_wins(self):
        # Same action may appear with different match clauses; first matching rule wins,
        # and a call matching no rule for that action falls through to default deny.
        policy = Policy.from_dict({
            "name": "test",
            "default": "deny",
            "rules": [
                {"action": "foo", "decision": "allow", "match": {"x": 1}},
                {"action": "foo", "decision": "request_approval", "match": {"x": 2}},
            ],
        })
        self.assertEqual(policy.evaluate("foo", {"x": 1}).decision, ALLOW)
        self.assertEqual(policy.evaluate("foo", {"x": 2}).decision, REQUEST_APPROVAL)
        self.assertEqual(policy.evaluate("foo", {"x": 3}).decision, DENY)
        self.assertEqual(policy.evaluate("foo").decision, DENY)

    def test_same_action_same_match_is_duplicate(self):
        with self.assertRaises(PolicyError):
            Policy.from_dict({"name": "t", "rules": [
                {"action": "foo", "decision": "allow", "match": {"x": 1}},
                {"action": "foo", "decision": "deny", "match": {"x": 1}},
            ]})

    def test_decision_to_dict(self):
        decision = self.policy.evaluate("read_order")
        d = decision.to_dict()
        self.assertEqual(d["action"], "read_order")
        self.assertEqual(d["decision"], ALLOW)
        self.assertEqual(d["policy"], "test")
        self.assertEqual(d["rule_index"], 0)


class TestPolicyLoad(unittest.TestCase):
    """Test loading policy from file."""

    def test_load_from_file(self):
        with tempfile.NamedTemporaryFile(mode="w", suffix=".json", delete=False) as f:
            json.dump({
                "name": "file-test",
                "default": "deny",
                "rules": [{"action": "foo", "decision": "allow"}],
            }, f)
            path = f.name
        try:
            policy = Policy.load(path)
            self.assertEqual(policy.name, "file-test")
        finally:
            Path(path).unlink()


class TestDecisionTests(unittest.TestCase):
    """Test decision test runner."""

    def test_run_tests_pass(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            policy_path = Path(tmpdir) / "policy.json"
            test_path = Path(tmpdir) / "tests.json"
            policy_path.write_text(json.dumps({
                "name": "test",
                "default": "deny",
                "rules": [
                    {"action": "read_order", "decision": "allow"},
                    {"action": "refund_order", "decision": "request_approval"},
                ],
            }))
            test_path.write_text(json.dumps({
                "policy": "policy.json",
                "cases": [
                    {"action": "read_order", "expect": "allow"},
                    {"action": "refund_order", "expect": "request_approval"},
                    {"action": "delete_order", "expect": "deny"},
                ],
            }))

            results = run_tests(test_path)
            self.assertEqual(len(results), 3)
            self.assertTrue(all(r.passed for r in results))

    def test_run_tests_fail(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            policy_path = Path(tmpdir) / "policy.json"
            test_path = Path(tmpdir) / "tests.json"
            policy_path.write_text(json.dumps({
                "name": "test",
                "default": "deny",
                "rules": [{"action": "read_order", "decision": "allow"}],
            }))
            test_path.write_text(json.dumps({
                "policy": "policy.json",
                "cases": [
                    {"action": "read_order", "expect": "deny"},  # Wrong expectation
                ],
            }))

            results = run_tests(test_path)
            self.assertEqual(len(results), 1)
            self.assertFalse(results[0].passed)
            self.assertEqual(results[0].expect, DENY)
            self.assertEqual(results[0].actual, ALLOW)

    def test_run_tests_legacy_expect_normalized(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            policy_path = Path(tmpdir) / "policy.json"
            test_path = Path(tmpdir) / "tests.json"
            policy_path.write_text(json.dumps({
                "name": "test",
                "default": "deny",
                "rules": [{"action": "refund_order", "decision": "request_approval"}],
            }))
            test_path.write_text(json.dumps({
                "policy": "policy.json",
                "cases": [
                    {"action": "refund_order", "expect": "request approval"},  # Legacy spelling
                ],
            }))

            results = run_tests(test_path)
            self.assertTrue(results[0].passed)

    def test_case_result_to_dict(self):
        result = CaseResult(
            action="foo",
            params={"x": 1},
            expect="allow",
            actual="deny",
            passed=False,
        )
        d = result.to_dict()
        self.assertEqual(d["action"], "foo")
        self.assertEqual(d["params"], {"x": 1})
        self.assertEqual(d["expect"], "allow")
        self.assertEqual(d["actual"], "deny")
        self.assertEqual(d["passed"], False)



class TestRunTestsNamesTheBrokenFile(unittest.TestCase):
    def test_invalid_policy_json_is_reported_against_the_policy_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / "p.json").write_text('{"name": "x",}', encoding="utf-8")
            tests = Path(tmp) / "p.tests.json"
            tests.write_text(json.dumps({"policy": "p.json", "cases": []}), encoding="utf-8")
            with self.assertRaises(PolicyError) as ctx:
                run_tests(tests)
        self.assertIn("p.json: not valid JSON", str(ctx.exception))
        self.assertNotIn("p.tests.json", str(ctx.exception))


if __name__ == "__main__":
    unittest.main()