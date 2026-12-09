"""Tests for CLI module."""
from __future__ import annotations

import json
import os
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

from plumbgate.approvals import ApprovalQueue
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
        self.assertEqual(code, 2)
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
        self.assertEqual(code, 2)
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
            "delete_order", "--", sys.executable, "-c", "print(1)"
        ])
        self.assertEqual(code, 4)

    def test_run_approval_creates_request(self):
        code, out, err = self.run_cli([
            "run", "--policy", str(self.policy_path),
            "--queue", str(self.queue_path),
            "--audit", str(self.audit_path),
            "refund_order", "--", sys.executable, "-c", "print(1)"
        ])
        self.assertEqual(code, 3)
        # Should print request ID
        self.assertEqual(len(out.strip()), 32)  # uuid4 hex

    def _run(self, *rest):
        return self.run_cli(["run", "--policy", str(self.policy_path), "--queue", str(self.queue_path),
                             "--audit", str(self.audit_path), *rest])

    def test_run_with_approval_id(self):
        from plumbgate.approvals import ApprovalQueue
        cmd = ["refund_order", "--param", "order_id=123", "--param-json", "amount=50",
               "--", sys.executable, "-c", "print(42)"]
        code, out, _ = self._run(*cmd)
        self.assertEqual(code, 3)
        queue = ApprovalQueue(self.queue_path)
        queue.approve(out.strip(), "reviewer1")
        code, out2, err = self._run("--approval-id", out.strip(), *cmd)
        self.assertEqual(code, 0, err)
        self.assertEqual(queue.get(out.strip()).status, "consumed")

    def test_run_approval_is_bound_to_the_command_line(self):
        # PG-01: approving `pay amount=10` with one command must not release a different command.
        from plumbgate.approvals import ApprovalQueue
        marker = self.root / "ran.txt"
        approved = ["refund_order", "--param-json", "amount=10", "--", sys.executable, "-c", "print('pay 10')"]
        code, out, _ = self._run(*approved)
        request_id = out.strip()
        queue = ApprovalQueue(self.queue_path)
        self.assertEqual(queue.get(request_id).params["argv"], approved[4:])  # the reviewer sees the command
        queue.approve(request_id, "reviewer1")
        other = [sys.executable, "-c", f"open({str(marker)!r}, 'w').write('99999')"]
        code, _, err = self._run("--approval-id", request_id, *approved[:3], "--", *other)
        self.assertEqual(code, 4)
        self.assertIn("fingerprint mismatch", err)
        self.assertFalse(marker.exists())
        self.assertEqual(queue.get(request_id).status, "approved")  # still usable for the approved command
        code, _, _ = self._run("--approval-id", request_id, *approved)
        self.assertEqual(code, 0)
        executed = [json.loads(l) for l in self.audit_path.read_text().splitlines() if '"executed"' in l]
        self.assertEqual(executed[-1]["params"]["argv"], approved[4:])

    @unittest.skipUnless(os.name == "nt", "PATHEXT lookup in the working directory is Windows behaviour")
    def test_run_starts_a_batch_file_found_by_name(self):
        # `run ... -- tool.cmd` used to resolve and bind the .cmd but then fail with WinError 2 at launch,
        # after an approval had already been spent.
        (self.root / "tool.cmd").write_text("@echo off\r\necho ran> ran.txt\r\n")
        old = os.getcwd()
        os.chdir(self.root)
        try:
            code, _, err = self._run("read_order", "--", "tool.cmd")
        finally:
            os.chdir(old)
        self.assertEqual(code, 0, err)
        self.assertTrue((self.root / "ran.txt").exists())

    @unittest.skipUnless(os.name == "nt", "cmd.exe re-parses the arguments of .bat/.cmd files on Windows only")
    def test_run_refuses_cmd_metacharacters_for_a_batch_file(self):
        # One approved argument `a"&echo x> pwned.txt&rem` made cmd.exe run a second command.
        (self.root / "tool.cmd").write_text("@echo off\r\necho %1\r\n")
        old = os.getcwd()
        os.chdir(self.root)
        try:
            for arg in ['a"&echo x> pwned.txt&rem', "a&echo x> pwned.txt", "%PATH%"]:
                code, _, err = self._run("read_order", "--", "tool.cmd", arg)
                self.assertEqual(code, 2, arg)
                self.assertIn("refusing to start a batch file", err)
            code, _, err = self._run("refund_order", "--", "tool.cmd", "a|b")
        finally:
            os.chdir(old)
        self.assertEqual(code, 2)
        self.assertFalse((self.root / "pwned.txt").exists())
        self.assertEqual(ApprovalQueue(self.queue_path).list(), [])  # nothing queued for review

    def test_run_refuses_a_command_that_is_not_found(self):
        # No unbound OS lookup at launch, and no request queued for a command that cannot start.
        code, _, err = self._run("refund_order", "--", "no-such-command-plumbgate-test")
        self.assertEqual(code, 2)
        self.assertIn("command not found", err)
        self.assertEqual(ApprovalQueue(self.queue_path).list(), [])

    def test_run_refuses_a_param_named_argv(self):
        code, _, _ = self._run("read_order", "--param", "argv=x", "--", sys.executable, "-c", "print(1)")
        self.assertEqual(code, 4)

    def test_run_params_are_not_swallowed_into_command(self):
        # --param after the action must bind to the approval fingerprint, not leak into the command
        code, out, err = self._run("refund_order", "--param", "order_id=123", "--param-json", "amount=50",
                                   "--", sys.executable, "-c", "print(42)")
        self.assertEqual(code, 3)
        from plumbgate.approvals import ApprovalQueue
        req = ApprovalQueue(self.queue_path).list()[0]
        self.assertEqual(req.params, {"order_id": "123", "amount": 50,
                                      "argv": [sys.executable, "-c", "print(42)"], "cwd": os.getcwd(),
                                      "exe": os.path.abspath(shutil.which(sys.executable))})

    def test_run_approval_is_bound_to_the_working_directory(self):
        # The same argv from another directory can run another program (./refund.py): refused.
        code, out, _ = self._run("refund_order", "--", sys.executable, "-c", "print(1)")
        request_id = out.strip()
        from plumbgate.approvals import ApprovalQueue
        ApprovalQueue(self.queue_path).approve(request_id, "reviewer1")
        old = os.getcwd()
        os.chdir(self.root)
        try:
            code, _, err = self._run("--approval-id", request_id, "refund_order", "--", sys.executable, "-c", "print(1)")
        finally:
            os.chdir(old)
        self.assertEqual(code, 4)
        self.assertIn("fingerprint mismatch", err)

    def test_params_stay_strings_unless_typed(self):
        # PG-02: `account=007` must stay "007" so a string match in a deny rule still applies.
        self.policy_path.write_text(json.dumps({"name": "t", "rules": [
            {"action": "refund", "match": {"account": "007"}, "decision": "deny"},
            {"action": "refund", "decision": "allow"}]}))
        for value in ("007", "1_000", " 5", "true", "null", ""):
            code, _, _ = self.run_cli(["check", "--policy", str(self.policy_path), "refund", "--param", f"account={value}"])
            self.assertEqual(code, 4 if value == "007" else 0, value)
        from plumbgate.cli import _parse_params
        self.assertEqual(_parse_params(["a=1"], ["b=1", "c=true", "d=\"x\"", "e=[1]"]),
                         {"a": "1", "b": 1, "c": True, "d": "x", "e": [1]})
        for bad in (["b=NaN"], ["b=nope"]):
            with self.assertRaises(ValueError):
                _parse_params([], bad)
        with self.assertRaises(ValueError):
            _parse_params(["a=1"], ["a=1"])

    def test_run_requires_double_dash_command(self):
        code, out, err = self.run_cli([
            "run", "--policy", str(self.policy_path),
            "--queue", str(self.queue_path),
            "--audit", str(self.audit_path),
            "read_order",
        ])
        self.assertEqual(code, 2)
        self.assertIn("--", err)

    def test_queue_and_audit_default_to_the_desktop_app_files(self):
        # PG-08: without --queue/--audit, run and approvals use $PLUMBGATE_HOME, which the GUI watches.
        import os
        from unittest import mock
        home = self.root / "home"
        with mock.patch.dict(os.environ, {"PLUMBGATE_HOME": str(home)}):
            code, out, _ = self.run_cli(["run", "--policy", str(self.policy_path), "refund_order",
                                         "--", sys.executable, "-c", "print(1)"])
            self.assertEqual(code, 3)
            self.assertIn(out.strip(), (home / "queue.json").read_text())
            code, out2, _ = self.run_cli(["approvals", "approve", out.strip(), "--reviewer", "a"])
            self.assertEqual(code, 0)
        self.assertIn("approval_approved", (home / "audit.jsonl").read_text())

    def test_help_works_for_commands_that_take_a_command(self):
        # SU-14: `run --help` / `mcp-proxy --help` used to exit 2 with "missing '-- COMMAND'".
        for cmd in ("run", "mcp-proxy"):
            code, out, _ = self.run_cli([cmd, "--help"])
            self.assertEqual(code, 0)
            self.assertIn("--queue", out)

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
            "--", sys.executable, "-c", "print(1)"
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