"""Tests for CLI module."""
from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from plumbgate.cli import main


class TestCLI(unittest.TestCase):
    """Test CLI commands."""

    def setUp(self):
        self.tmpdir = tempfile.TemporaryDirectory()
        self.root = Path(self.tmpdir.name)
        self.policy_path = self.root / "policy.json"
        self.queue_path = self.root / "queue.json"
        self.audit_path = self.root / "audit.log"
        self.test_path = self.root / "tests.json"

        self.policy_path.write_text(json.dumps({
            "name": "test",
            "default": "deny",
            "rules": [
                {"action": "read_order", "decision": "allow"},
                {"action": "refund_order", "decision": "request_approval", "reason": "refunds need review"},
                {"action": "delete_order", "decision": "deny", "reason": "not allowed"},
            ],
        }))

        self.test_path.write_text(json.dumps({
            "policy": "policy.json",
            "cases": [
                {"action": "read_order", "expect": "allow"},
                {"action": "refund_order", "expect": "request_approval"},
                {"action": "delete_order", "expect": "deny"},
                {"action": "nuke", "expect": "deny"},
            ],
        }))

    def tearDown(self):
        self.tmpdir.cleanup()

    def run_cli(self, args: list[str]) -> tuple[int, str, str]:
        """Run CLI via main() and return (exit_code, stdout, stderr)."""
        import io
        old_stdout, old_stderr = sys.stdout, sys.stderr
        sys.stdout = io.StringIO()
        sys.stderr = io.StringIO()
        try:
            exit_code = main(args)
        except SystemExit as e:
            exit_code = e.code
        finally:
            stdout = sys.stdout.getvalue()
            stderr = sys.stderr.getvalue()
            sys.stdout, sys.stderr = old_stdout, old_stderr
        return exit_code, stdout, stderr

    def test_check_allow(self):
        code, out, err = self.run_cli(["check", "--policy", str(self.policy_path), "read_order"])
        self.assertEqual(code, 0)
        self.assertIn("read_order", out)
        self.assertIn("allow", out)

    def test_check_approval(self):
        code, out, err = self.run_cli(["check", "--policy", str(self.policy_path), "refund_order"])
        self.assertEqual(code, 3)
        self.assertIn("refund_order", out)
        self.assertIn("request_approval", out)

    def test_check_deny(self):
        code, out, err = self.run_cli(["check", "--policy", str(self.policy_path), "delete_order"])
        self.assertEqual(code, 4)
        self.assertIn("delete_order", out)
        self.assertIn("deny", out)

    def test_check_unlisted_deny(self):
        code, out, err = self.run_cli(["check", "--policy", str(self.policy_path), "unknown_action"])
        self.assertEqual(code, 4)
        self.assertIn("unknown_action", out)
        self.assertIn("deny", out)

    def test_check_with_params(self):
        code, out, err = self.run_cli([
            "check", "--policy", str(self.policy_path),
            "refund_order", "--param", "currency=EUR"
        ])
        self.assertEqual(code, 3)

    def test_test_pass(self):
        code, out, err = self.run_cli(["test", str(self.test_path)])
        self.assertEqual(code, 0)
        self.assertIn("PASS", out)
        self.assertIn("4/4 passed", out)

    def test_test_fail(self):
        # Create a test file with a failing case
        fail_test = self.root / "fail_tests.json"
        fail_test.write_text(json.dumps({
            "policy": "policy.json",
            "cases": [
                {"action": "read_order", "expect": "deny"},  # Wrong expectation
            ],
        }))
        code, out, err = self.run_cli(["test", str(fail_test)])
        self.assertEqual(code, 1)
        self.assertIn("FAIL", out)

    def test_approvals_list_empty(self):
        code, out, err = self.run_cli(["approvals", "--queue", str(self.queue_path), "list"])
        self.assertEqual(code, 0)
        self.assertIn("no requests", out.lower())

    def test_approvals_submit_approve_list(self):
        # Submit via queue directly, then test CLI
        from plumbgate.approvals import ApprovalQueue
        queue = ApprovalQueue(self.queue_path)
        req = queue.submit("refund_order", {"order_id": "123"}, "test")

        code, out, err = self.run_cli(["approvals", "--queue", str(self.queue_path), "list"])
        self.assertEqual(code, 0)
        self.assertIn(req.id[:8], out)  # First 8 chars of ID

        code, out, err = self.run_cli([
            "approvals", "--queue", str(self.queue_path),
            "approve", req.id, "--reviewer", "reviewer1"
        ])
        self.assertEqual(code, 0)
        self.assertIn("approved", out)

        code, out, err = self.run_cli(["approvals", "--queue", str(self.queue_path), "list", "--status", "approved"])
        self.assertEqual(code, 0)
        self.assertIn(req.id[:8], out)

    def test_approvals_reject(self):
        from plumbgate.approvals import ApprovalQueue
        queue = ApprovalQueue(self.queue_path)
        req = queue.submit("refund_order", {"order_id": "123"}, "test")

        code, out, err = self.run_cli([
            "approvals", "--queue", str(self.queue_path),
            "reject", req.id, "--reviewer", "reviewer1"
        ])
        self.assertEqual(code, 0)
        self.assertIn("rejected", out)

    def test_approvals_approve_requires_reviewer(self):
        from plumbgate.approvals import ApprovalQueue
        queue = ApprovalQueue(self.queue_path)
        req = queue.submit("refund_order", {"order_id": "123"}, "test")

        code, out, err = self.run_cli([
            "approvals", "--queue", str(self.queue_path),
            "approve", req.id, "--reviewer", ""
        ])
        self.assertEqual(code, 1)
        self.assertIn("reviewer is required", err)

    def test_approvals_cannot_approve_twice(self):
        from plumbgate.approvals import ApprovalQueue
        queue = ApprovalQueue(self.queue_path)
        req = queue.submit("refund_order", {"order_id": "123"}, "test")
        queue.approve(req.id, "reviewer1")

        code, out, err = self.run_cli([
            "approvals", "--queue", str(self.queue_path),
            "approve", req.id, "--reviewer", "reviewer2"
        ])
        self.assertEqual(code, 1)
        self.assertIn("not pending", err)

    def test_run_allow(self):
        code, out, err = self.run_cli([
            "run", "--policy", str(self.policy_path),
            "--queue", str(self.queue_path),
            "--audit", str(self.audit_path),
            "read_order", "--", sys.executable, "-c", "print(42)"
        ])
        self.assertEqual(code, 0)

    def test_run_deny(self):
        code, out, err = self.run_cli([
            "run", "--policy", str(self.policy_path),
            "--queue", str(self.queue_path),
            "--audit", str(self.audit_path),
            "delete_order", "--", "echo", "hello"
        ])
        self.assertEqual(code, 4)

    def test_run_approval_creates_request(self):
        code, out, err = self.run_cli([
            "run", "--policy", str(self.policy_path),
            "--queue", str(self.queue_path),
            "--audit", str(self.audit_path),
            "refund_order", "--", "echo", "hello"
        ])
        self.assertEqual(code, 3)
        # Should print request ID
        self.assertEqual(len(out.strip()), 32)  # uuid4 hex

    def test_run_with_approval_id(self):
        from plumbgate.approvals import ApprovalQueue
        queue = ApprovalQueue(self.queue_path)
        req = queue.submit("refund_order", {"order_id": 123, "amount": 50}, "test")  # CLI --param infers ints
        queue.approve(req.id, "reviewer1")

        code, out, err = self.run_cli([
            "run", "--policy", str(self.policy_path),
            "--queue", str(self.queue_path),
            "--audit", str(self.audit_path),
            "--approval-id", req.id,
            "refund_order", "--param", "order_id=123", "--param", "amount=50",
            "--", sys.executable, "-c", "print(42)"
        ])
        self.assertEqual(code, 0)
        self.assertEqual(queue.get(req.id).status, "consumed")

    def test_run_params_are_not_swallowed_into_command(self):
        # --param after the action must bind to the approval fingerprint, not leak into the command
        code, out, err = self.run_cli([
            "run", "--policy", str(self.policy_path),
            "--queue", str(self.queue_path),
            "--audit", str(self.audit_path),
            "refund_order", "--param", "order_id=123", "--param", "amount=50",
            "--", sys.executable, "-c", "print(42)"
        ])
        self.assertEqual(code, 3)
        from plumbgate.approvals import ApprovalQueue
        req = ApprovalQueue(self.queue_path).list()[0]
        self.assertEqual(req.params, {"order_id": 123, "amount": 50})

    def test_run_requires_double_dash_command(self):
        code, out, err = self.run_cli([
            "run", "--policy", str(self.policy_path),
            "--queue", str(self.queue_path),
            "--audit", str(self.audit_path),
            "read_order",
        ])
        self.assertEqual(code, 2)
        self.assertIn("--", err)

    def test_run_wrong_params_with_approval_id(self):
        from plumbgate.approvals import ApprovalQueue
        queue = ApprovalQueue(self.queue_path)
        req = queue.submit("refund_order", {"order_id": "123", "amount": 50}, "test")
        queue.approve(req.id, "reviewer1")

        code, out, err = self.run_cli([
            "run", "--policy", str(self.policy_path),
            "--queue", str(self.queue_path),
            "--audit", str(self.audit_path),
            "--approval-id", req.id,
            "refund_order", "--param", "order_id=123", "--param", "amount=500",
            "--", "echo", "refunded"
        ])
        self.assertEqual(code, 4)

    def test_audit_export_jsonl(self):
        from plumbgate.audit import AuditLog
        audit = AuditLog(self.audit_path)
        audit.record("test", action="foo")
        code, out, err = self.run_cli([
            "audit", "export", "--audit", str(self.audit_path), "--format", "jsonl"
        ])
        self.assertEqual(code, 0)
        self.assertIn("foo", out)

    def test_audit_export_json(self):
        from plumbgate.audit import AuditLog
        audit = AuditLog(self.audit_path)
        audit.record("test", action="foo")
        code, out, err = self.run_cli([
            "audit", "export", "--audit", str(self.audit_path), "--format", "json"
        ])
        self.assertEqual(code, 0)
        data = json.loads(out)
        self.assertIsInstance(data, list)

    def test_audit_export_csv(self):
        from plumbgate.audit import AuditLog
        audit = AuditLog(self.audit_path)
        audit.record("decision", action="read_order", decision="allow", policy="test", request_id="", reviewer="", outcome="", reason="")
        code, out, err = self.run_cli([
            "audit", "export", "--audit", str(self.audit_path), "--format", "csv"
        ])
        self.assertEqual(code, 0)
        self.assertIn("read_order", out)
        self.assertIn("ts,event,action", out)  # Header

    def test_audit_export_to_file(self):
        from plumbgate.audit import AuditLog
        audit = AuditLog(self.audit_path)
        audit.record("test", action="foo")
        out_file = self.root / "export.json"
        code, out, err = self.run_cli([
            "audit", "export", "--audit", str(self.audit_path), "--format", "json", "--out", str(out_file)
        ])
        self.assertEqual(code, 0)
        self.assertEqual(out, "")  # No stdout when --out specified
        self.assertTrue(out_file.exists())


if __name__ == "__main__":
    unittest.main()