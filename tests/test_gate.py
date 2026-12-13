"""Tests for gate module."""
from __future__ import annotations

import contextlib
import io
import json
import tempfile
import unittest
from pathlib import Path

from plumbgate.approvals import ApprovalQueue
from plumbgate.audit import AuditLog
from plumbgate.gate import ApprovalRequired, Denied, Gate
from plumbgate.policy import Policy


class TestGate(unittest.TestCase):
    """Test Gate enforcement."""

    def setUp(self):
        self.tmpdir = tempfile.TemporaryDirectory()
        tmp_path = Path(self.tmpdir.name)
        self.policy = Policy.from_dict({
            "name": "test",
            "default": "deny",
            "rules": [
                {"action": "read_order", "decision": "allow"},
                {"action": "refund_order", "decision": "request_approval", "reason": "refunds need review"},
                {"action": "delete_order", "decision": "deny", "reason": "not allowed"},
            ],
        })
        self.queue = ApprovalQueue(tmp_path / "queue.json")
        self.audit = AuditLog(tmp_path / "audit.log")
        self.gate = Gate(self.policy, self.queue, self.audit)

    def tearDown(self):
        self.tmpdir.cleanup()

    def test_check_dry_run(self):
        decision = self.gate.check("read_order")
        self.assertEqual(decision.decision, "allow")
        decision = self.gate.check("refund_order")
        self.assertEqual(decision.decision, "request_approval")
        decision = self.gate.check("delete_order")
        self.assertEqual(decision.decision, "deny")

    def test_check_audits_decision(self):
        self.gate.check("read_order")
        with self.audit.path.open() as f:
            lines = f.readlines()
        self.assertEqual(len(lines), 1)
        entry = json.loads(lines[0])
        self.assertEqual(entry["event"], "decision")
        self.assertEqual(entry["action"], "read_order")

    def test_wrap_allow_calls_tool(self):
        def tool_fn(**kwargs):
            return {"result": "ok", **kwargs}

        wrapped = self.gate.wrap(tool_fn, "read_order")
        result = wrapped(order_id="123")
        self.assertEqual(result["result"], "ok")
        self.assertEqual(result["order_id"], "123")

    def test_wrap_allow_audits_executed(self):
        def tool_fn(**kwargs):
            return "ok"

        self.gate.wrap(tool_fn, "read_order")()
        with self.audit.path.open() as f:
            lines = f.readlines()
        # Should have decision + executed
        self.assertEqual(len(lines), 2)
        executed = json.loads(lines[1])
        self.assertEqual(executed["event"], "executed")
        self.assertEqual(executed["outcome"], "success")

    def test_wrap_deny_raises_denied(self):
        def tool_fn(**kwargs):
            return "ok"

        wrapped = self.gate.wrap(tool_fn, "delete_order")
        with self.assertRaises(Denied) as cm:
            wrapped()
        self.assertIn("denied", str(cm.exception))

    def test_wrap_deny_tool_not_called(self):
        called = []

        def tool_fn(**kwargs):
            called.append(True)
            return "ok"

        wrapped = self.gate.wrap(tool_fn, "delete_order")
        with self.assertRaises(Denied):
            wrapped()
        self.assertEqual(len(called), 0)

    def test_wrap_deny_audits_blocked(self):
        def tool_fn(**kwargs):
            return "ok"

        with self.assertRaises(Denied):
            self.gate.wrap(tool_fn, "delete_order")()
        with self.audit.path.open() as f:
            lines = f.readlines()
        blocked = json.loads(lines[1])
        self.assertEqual(blocked["event"], "blocked")
        self.assertEqual(blocked["action"], "delete_order")

    def test_wrap_approval_request_raises_approval_required(self):
        def tool_fn(**kwargs):
            return "ok"

        wrapped = self.gate.wrap(tool_fn, "refund_order")
        with self.assertRaises(ApprovalRequired) as cm:
            wrapped(order_id="123", amount=50)
        self.assertIsNotNone(cm.exception.request_id)

    def test_wrap_approval_tool_not_called(self):
        called = []

        def tool_fn(**kwargs):
            called.append(True)
            return "ok"

        with self.assertRaises(ApprovalRequired):
            self.gate.wrap(tool_fn, "refund_order")()
        self.assertEqual(len(called), 0)

    def test_wrap_approval_audits_approval_requested(self):
        def tool_fn(**kwargs):
            return "ok"

        with self.assertRaises(ApprovalRequired):
            self.gate.wrap(tool_fn, "refund_order")(order_id="123")
        with self.audit.path.open() as f:
            lines = f.readlines()
        # decision + approval_requested
        self.assertEqual(len(lines), 2)
        appr = json.loads(lines[1])
        self.assertEqual(appr["event"], "approval_requested")
        self.assertIn("request_id", appr)

    def test_wrap_approval_with_valid_approval_id(self):
        def tool_fn(**kwargs):
            return {"result": "refunded"}

        # Submit and approve
        req = self.queue.submit("refund_order", {"order_id": "123", "amount": 50}, "test")
        self.queue.approve(req.id, "reviewer1")

        # Call with approval_id
        result = self.gate.wrap(tool_fn, "refund_order")(order_id="123", amount=50, approval_id=req.id)
        self.assertEqual(result["result"], "refunded")

    def test_wrap_approval_consumes_request(self):
        def tool_fn(**kwargs):
            return "ok"

        req = self.queue.submit("refund_order", {"order_id": "123", "amount": 50}, "test")
        self.queue.approve(req.id, "reviewer1")
        self.gate.wrap(tool_fn, "refund_order")(order_id="123", amount=50, approval_id=req.id)
        consumed = self.queue.get(req.id)
        self.assertEqual(consumed.status, "consumed")

    def test_wrap_approval_audits_approval_consumed_and_executed(self):
        def tool_fn(**kwargs):
            return "ok"

        req = self.queue.submit("refund_order", {"order_id": "123", "amount": 50}, "test")
        self.queue.approve(req.id, "reviewer1")
        self.gate.wrap(tool_fn, "refund_order")(order_id="123", amount=50, approval_id=req.id)
        with self.audit.path.open() as f:
            lines = f.readlines()
        # decision + approval_consumed + executed
        self.assertEqual(len(lines), 3)
        appr = json.loads(lines[1])
        self.assertEqual(appr["event"], "approval_consumed")
        exec_entry = json.loads(lines[2])
        self.assertEqual(exec_entry["event"], "executed")
        self.assertEqual(exec_entry["outcome"], "success")

    def test_wrap_approval_wrong_params_blocked(self):
        def tool_fn(**kwargs):
            return "ok"

        req = self.queue.submit("refund_order", {"order_id": "123", "amount": 50}, "test")
        self.queue.approve(req.id, "reviewer1")
        with self.assertRaises(Denied):
            self.gate.wrap(tool_fn, "refund_order")(order_id="123", amount=500, approval_id=req.id)
        # Request should still be approved (not consumed)
        still = self.queue.get(req.id)
        self.assertEqual(still.status, "approved")

    def test_wrap_approval_wrong_params_audits_blocked(self):
        def tool_fn(**kwargs):
            return "ok"

        req = self.queue.submit("refund_order", {"order_id": "123", "amount": 50}, "test")
        self.queue.approve(req.id, "reviewer1")
        with self.assertRaises(Denied):
            self.gate.wrap(tool_fn, "refund_order")(order_id="123", amount=500, approval_id=req.id)
        with self.audit.path.open() as f:
            lines = f.readlines()
        blocked = json.loads(lines[1])
        self.assertEqual(blocked["event"], "blocked")

    def test_wrap_approval_nonexistent_id_blocked(self):
        def tool_fn(**kwargs):
            return "ok"

        with self.assertRaises(Denied):
            self.gate.wrap(tool_fn, "refund_order")(order_id="123", approval_id="nonexistent")
        with self.audit.path.open() as f:
            lines = f.readlines()
        blocked = json.loads(lines[1])
        self.assertEqual(blocked["event"], "blocked")

    def test_wrap_approval_already_consumed_blocked(self):
        def tool_fn(**kwargs):
            return "ok"

        req = self.queue.submit("refund_order", {"order_id": "123", "amount": 50}, "test")
        self.queue.approve(req.id, "reviewer1")
        self.queue.consume(req.id, "refund_order", {"order_id": "123", "amount": 50})
        with self.assertRaises(Denied):
            self.gate.wrap(tool_fn, "refund_order")(order_id="123", amount=50, approval_id=req.id)

    def test_wrap_tool_exception_propagates_after_audit(self):
        def tool_fn(**kwargs):
            raise ValueError("tool failed")

        with self.assertRaises(ValueError):
            self.gate.wrap(tool_fn, "read_order")()
        with self.audit.path.open() as f:
            lines = f.readlines()
        exec_entry = json.loads(lines[1])
        self.assertEqual(exec_entry["event"], "executed")
        self.assertEqual(exec_entry["outcome"], "error")
        self.assertIn("tool failed", exec_entry["reason"])

    def test_guard_decorator(self):
        @self.gate.guard("read_order")
        def my_tool(order_id: str):
            return f"read {order_id}"

        result = my_tool(order_id="123")
        self.assertEqual(result, "read 123")

    def test_fail_closed_on_evaluation_error(self):
        class BrokenPolicy(Policy):
            def evaluate(self, action, params=None):
                raise RuntimeError("eval failed")

        ran = []
        gate = Gate(BrokenPolicy.from_dict(self.policy.to_dict()), self.queue, self.audit)
        with self.assertRaises(RuntimeError):
            gate.execute(lambda **kw: ran.append(kw), "read_order", {})
        self.assertEqual(ran, [])

    def test_deeply_nested_params_are_denied_before_anything_is_queued(self):
        deep: list = []
        for _ in range(150):
            deep = [deep]
        ran = []
        for action in ("read_order", "refund_order"):
            with self.assertRaises(Denied) as ctx:
                self.gate.execute(lambda **kw: ran.append(kw), action, {"x": deep})
            self.assertIn("nested deeper", str(ctx.exception))
        self.assertEqual((ran, self.queue.list()), ([], []))

    def test_approval_id_in_params_is_refused_not_consumed(self):
        # PG-31: a model-supplied approval_id never reaches the approval channel.
        req = self.queue.submit("refund_order", {"order_id": "123"}, "test")
        self.queue.approve(req.id, "r")
        ran = []
        with self.assertRaises(Denied) as ctx:
            self.gate.execute(lambda **kw: ran.append(kw), "refund_order", {"order_id": "123", "approval_id": req.id})
        self.assertIn("reserved", str(ctx.exception))
        self.assertEqual((ran, self.queue.get(req.id).status), ([], "approved"))

    def test_audit_failure_after_execution_returns_result_and_does_not_rerun(self):
        # PG-11: the tool ran; an audit write failure must not be reported as "not executed".
        calls = []

        def tool(**kw):
            calls.append(kw)
            return "refunded"

        real_record = self.audit.record

        def flaky(event, **fields):
            if event == "executed":
                raise OSError("disk full")
            return real_record(event, **fields)

        self.audit.record = flaky
        err = io.StringIO()
        with contextlib.redirect_stderr(err):
            self.assertEqual(self.gate.execute(tool, "read_order", {"order_id": "1"}), "refunded")
        self.assertEqual(len(calls), 1)
        self.assertIn("audit entry was not written", err.getvalue())

    def test_redacted_params_never_reach_disk_but_approval_still_binds(self):
        # PG-12
        gate = Gate(self.policy, self.queue, self.audit, redact=["card"])
        with self.assertRaises(ApprovalRequired) as held:
            gate.execute(lambda **kw: kw, "refund_order", {"order_id": "1", "card": "4111111111111111"})
        request_id = held.exception.request_id
        self.assertEqual(self.queue.get(request_id).params, {"order_id": "1", "card": "[redacted]"})
        self.queue.approve(request_id, "r", audit=self.audit)
        with self.assertRaises(Denied):  # a different card number is a different call
            # Not digits-only: a bare number like "5500" also turns up in timestamps and hashes on disk.
            gate.execute(lambda **kw: kw, "refund_order", {"order_id": "1", "card": "card-5500-x"}, approval_id=request_id)
        got = gate.execute(lambda **kw: kw, "refund_order", {"order_id": "1", "card": "4111111111111111"},
                           approval_id=request_id)
        self.assertEqual(got["card"], "4111111111111111")  # the tool gets the real value
        on_disk = self.audit.path.read_text() + self.queue.path.read_text()
        self.assertNotIn("4111111111111111", on_disk)
        self.assertNotIn("card-5500-x", on_disk)

    def test_retried_held_call_reuses_the_pending_request(self):
        # PG-14
        ids = set()
        for _ in range(3):
            with self.assertRaises(ApprovalRequired) as held:
                self.gate.execute(lambda **kw: kw, "refund_order", {"order_id": "1"})
            ids.add(held.exception.request_id)
        self.assertEqual(len(ids), 1)
        request = self.queue.get(ids.pop())
        self.assertEqual((request.policy, request.reason), ("test", "refunds need review"))  # PG-17

    def test_bind_is_approved_audited_and_passed_but_not_evaluated(self):
        policy = Policy.from_dict({"name": "p", "rules": [
            {"action": "pay", "decision": "request_approval", "params": {"amount": {"type": "number"}}}]})
        gate = Gate(policy, self.queue, self.audit)
        with self.assertRaises(ApprovalRequired) as held:
            gate.execute(lambda **kw: kw, "pay", {"amount": 10}, bind={"argv": ["pay", "10"]})
        self.queue.approve(held.exception.request_id, "r")
        with self.assertRaises(Denied):
            gate.execute(lambda **kw: kw, "pay", {"amount": 10}, approval_id=held.exception.request_id,
                         bind={"argv": ["pay", "99999"]})
        got = gate.execute(lambda **kw: kw, "pay", {"amount": 10}, approval_id=held.exception.request_id,
                           bind={"argv": ["pay", "10"]})
        self.assertEqual(got, {"amount": 10, "argv": ["pay", "10"]})


    def test_wrapped_tool_refuses_positional_arguments(self):
        # A positional value used to land in approval_id, and the tool ran with its defaults.
        wrapped = self.gate.wrap(lambda **kw: kw, "read_order")
        with self.assertRaises(TypeError):
            wrapped("123")

    def test_redact_given_as_a_string_redacts_that_parameter(self):
        gate = Gate(self.policy, self.queue, self.audit, redact="order_id")
        gate.wrap(lambda **kw: kw, "read_order")(order_id="secret-1", a="visible")
        executed = [e for e in self.audit.query() if e["event"] == "executed"][-1]
        self.assertEqual(executed["params"], {"order_id": "[redacted]", "a": "visible"})

    def test_interrupted_tool_is_audited(self):
        def tool_fn(**kwargs):
            raise KeyboardInterrupt
        with self.assertRaises(KeyboardInterrupt):
            self.gate.wrap(tool_fn, "read_order")(order_id="1")
        executed = [e for e in self.audit.query() if e["event"] == "executed"]
        self.assertEqual(executed[-1]["outcome"], "interrupted")


if __name__ == "__main__":
    unittest.main()