"""1.2 additions: parameter constraints, lint, cancel/expiry and audit verify through the CLI."""
from __future__ import annotations

import contextlib
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path

from plumbgate import ApprovalQueue, AuditLog, Policy, validate_policy_dict
from plumbgate.batch import ToolCall
from plumbgate.cli import SIMULATION_NOTE, main
from plumbgate.diff import diff_policies, format_diff

RULE = {"action": "refund_order", "decision": "request_approval",
        "params": {"amount": {"type": "number", "max": 500}, "currency": {"enum": ["EUR", "USD"], "required": False}}}


def policy(max_amount=500):
    rule = json.loads(json.dumps(RULE))
    rule["params"]["amount"]["max"] = max_amount
    return {"name": "p", "default": "deny", "rules": [rule, {"action": "read_order", "decision": "allow"}]}


def run_cli(argv):
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        try:
            code = main(argv)
        except SystemExit as e:
            code = e.code
    return code, out.getvalue(), err.getvalue()


class TestParamConstraints(unittest.TestCase):
    def test_round_trip_and_evaluation(self):
        loaded = Policy.from_dict(policy())
        self.assertEqual(Policy.from_dict(loaded.to_dict()).to_dict(), loaded.to_dict())
        self.assertEqual(loaded.to_dict()["rules"][0]["params"], RULE["params"])
        self.assertEqual(loaded.evaluate("refund_order", {"amount": 500}).decision, "request_approval")
        self.assertEqual(loaded.evaluate("refund_order", {"amount": 12.5, "currency": "EUR"}).decision, "request_approval")
        denied = loaded.evaluate("refund_order", {"amount": 500.01})
        self.assertEqual((denied.decision, denied.rule_index), ("deny", 0))
        self.assertEqual(loaded.evaluate("refund_order", {"amount": 1, "currency": "GBP"}).decision, "deny")
        self.assertEqual(loaded.evaluate("read_order", {"anything": [1, 2]}).decision, "allow")

    def test_editor_validation_reports_schema_paths(self):
        bad = policy()
        bad["rules"][0]["params"]["amount"]["type"] = "money"
        paths = [issue.path for issue in validate_policy_dict(bad)]
        self.assertEqual(paths, ["$.rules[0].params.amount.type"])
        self.assertEqual(validate_policy_dict(policy()), [])

    def test_diff_reports_constraint_changes_and_affected_calls(self):
        calls = [ToolCall(1, "refund_order", {"amount": 300}), ToolCall(2, "refund_order", {"amount": 50})]
        result = diff_policies(Policy.from_dict(policy(500)), Policy.from_dict(policy(100)), calls)
        self.assertEqual([c.kind for c in result.rules], ["changed"])
        self.assertEqual([(d.line, d.old, d.new) for d in result.decisions], [(1, "request_approval", "deny")])
        self.assertIn("parameter constraints changed", format_diff(result))


class TestCliAdditions(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.work = Path(self._tmp.name)
        self.policy = str(self.work / "policy.json")
        self.queue = str(self.work / "queue.json")
        self.audit = str(self.work / "audit.jsonl")
        Path(self.policy).write_text(json.dumps(policy()), encoding="utf-8")

    def test_simulation_commands_say_so_and_leave_no_trace(self):
        code, out, err = run_cli(["check", "--policy", self.policy, "refund_order", "--param-json", "amount=40"])
        self.assertEqual(code, 4)
        self.assertIn(SIMULATION_NOTE, err)
        self.assertFalse(Path(self.queue).exists() or Path(self.audit).exists())

    def test_run_is_labelled_enforced_and_explains_the_block(self):
        base = ["run", "--policy", self.policy, "--queue", self.queue, "--audit", self.audit]
        code, _, err = run_cli(base + ["refund_order", "--param-json", "amount=9000", "--", sys.executable, "-c", "raise SystemExit(9)"])
        self.assertEqual(code, 1)
        self.assertIn("[ENFORCED]", err)
        self.assertIn("above the maximum", err)
        code, out, err = run_cli(base + ["refund_order", "--param-json", "amount=40", "--", sys.executable, "-c", "raise SystemExit(9)"])
        self.assertEqual(code, 4)
        self.assertIn("command NOT run", err)
        request_id = out.strip()

        # cancel through the CLI, then the approval id is useless
        code, out, _ = run_cli(["approvals", "--queue", self.queue, "--audit", self.audit, "cancel", request_id, "--reviewer", "alice"])
        self.assertEqual((code, out.strip()), (0, f"cancelled {request_id}"))
        code, _, err = run_cli(base + ["--approval-id", request_id, "refund_order", "--param-json", "amount=40",
                                       "--", sys.executable, "-c", "raise SystemExit(9)"])
        self.assertEqual(code, 1)
        self.assertIn("status=cancelled", err)
        code, out, _ = run_cli(["approvals", "--queue", self.queue, "list"])
        self.assertIn("cancelled", out)
        self.assertIn("expires_at=", out)
        cancelled = AuditLog(self.audit).query(events="approval_cancelled")
        self.assertEqual((cancelled[0]["action"], cancelled[0]["reviewer"]), ("refund_order", "alice"))

    def test_audit_verify_exit_codes(self):
        log = AuditLog(self.audit)
        log.record("decision", action="a", decision="allow")
        log.record("executed", action="a", outcome="success")
        code, out, _ = run_cli(["audit", "verify", "--audit", self.audit])
        self.assertEqual(code, 0)
        self.assertIn("hash chain intact", out)
        text = Path(self.audit).read_text(encoding="utf-8").replace('"allow"', '"deny"')
        Path(self.audit).write_text(text, encoding="utf-8")
        code, out, _ = run_cli(["audit", "verify", "--audit", self.audit])
        self.assertEqual(code, 1)
        self.assertIn("PROBLEM  line 1: entry was modified", out)

    def test_lint_exit_codes(self):
        code, out, _ = run_cli(["lint", self.policy])  # read_order is allowed with no params schema
        self.assertEqual(code, 1)
        self.assertIn("rule 1 (read_order -> allow) has no 'params' schema", out)
        constrained = policy()
        constrained["rules"][1]["params"] = {"order_id": {"type": "string"}}
        Path(self.policy).write_text(json.dumps(constrained), encoding="utf-8")
        self.assertEqual(run_cli(["lint", self.policy])[0], 0)
        shadowed = constrained
        shadowed["rules"].append({"action": "read_order", "decision": "deny", "match": {"order_id": "A-1"}})
        Path(self.policy).write_text(json.dumps(shadowed), encoding="utf-8")
        code, out, _ = run_cli(["lint", self.policy])
        self.assertEqual(code, 1)
        self.assertIn("unreachable", out)

    def test_broken_inputs_give_one_line_errors_and_run_nothing(self):
        marker = self.work / "ran"
        command = ["--", sys.executable, "-c", f"open(r'{marker}', 'w').close()"]
        base = ["run", "--queue", self.queue, "--audit", self.audit]
        for bad in ("missing.json", self.policy):
            if bad == self.policy:
                Path(self.policy).write_text('{"name": "p", "default": "allow", "rules": []}', encoding="utf-8")
            code, _, err = run_cli(base + ["--policy", str(self.work / bad) if bad == "missing.json" else bad, "read_order"] + command)
            self.assertEqual(code, 2)
            self.assertTrue(err.startswith("error: "), err)
            self.assertNotIn("Traceback", err)
        self.assertFalse(marker.exists())

    def test_expired_request_shows_as_expired(self):
        queue = ApprovalQueue(self.queue, ttl_seconds=-1)
        request = queue.submit("refund_order", {"amount": 1}, "p")
        self.assertEqual(queue.get(request.id).status, "expired")
        self.assertEqual(queue.pending_count(), 0)
        code, out, _ = run_cli(["approvals", "--queue", self.queue, "list", "--status", "expired"])
        self.assertIn(request.id, out)
        code, _, err = run_cli(["approvals", "--queue", self.queue, "approve", request.id, "--reviewer", "alice"])
        self.assertEqual(code, 2)
        self.assertIn("status=expired", err)


if __name__ == "__main__":
    unittest.main()
