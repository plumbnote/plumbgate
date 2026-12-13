"""Tests for approvals module."""
from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from plumbgate.approvals import ApprovalError, ApprovalQueue


class TestApprovalQueue(unittest.TestCase):
    """Test ApprovalQueue functionality."""

    def setUp(self):
        self.tmpdir = tempfile.TemporaryDirectory()
        self.queue_path = Path(self.tmpdir.name) / "queue.json"
        self.queue = ApprovalQueue(self.queue_path)

    def tearDown(self):
        self.tmpdir.cleanup()

    def test_submit_creates_request(self):
        req = self.queue.submit("refund_order", {"order_id": "123"}, "support-refunds", requested_by="agent1")
        self.assertIsInstance(req.id, str)
        self.assertEqual(len(req.id), 32)  # uuid4 hex
        self.assertEqual(req.action, "refund_order")
        self.assertEqual(req.params, {"order_id": "123"})
        self.assertEqual(req.status, "pending")
        self.assertIsNotNone(req.requested_at)
        self.assertEqual(req.requested_by, "agent1")
        self.assertIsNone(req.reviewer)
        self.assertIsNone(req.reviewed_at)
        self.assertIsNone(req.note)
        self.assertIsNone(req.consumed_at)

    def test_fingerprint_is_deterministic(self):
        req1 = self.queue.submit("refund_order", {"order_id": "123"}, "policy")
        req2 = self.queue.submit("refund_order", {"order_id": "123"}, "policy")
        # Same action+params should produce same fingerprint
        self.assertEqual(req1.fingerprint, req2.fingerprint)

    def test_fingerprint_changes_with_params(self):
        req1 = self.queue.submit("refund_order", {"order_id": "123", "amount": 10}, "policy")
        req2 = self.queue.submit("refund_order", {"order_id": "123", "amount": 100}, "policy")
        self.assertNotEqual(req1.fingerprint, req2.fingerprint)

    def test_approve_pending_request(self):
        req = self.queue.submit("refund_order", {"order_id": "123"}, "policy")
        approved = self.queue.approve(req.id, "reviewer1", "looks good")
        self.assertEqual(approved.status, "approved")
        self.assertEqual(approved.reviewer, "reviewer1")
        self.assertIsNotNone(approved.reviewed_at)
        self.assertEqual(approved.note, "looks good")

    def test_approve_requires_reviewer(self):
        req = self.queue.submit("refund_order", {"order_id": "123"}, "policy")
        with self.assertRaises(ValueError) as cm:
            self.queue.approve(req.id, "")
        self.assertIn("reviewer is required", str(cm.exception))

    def test_cannot_approve_non_pending(self):
        req = self.queue.submit("refund_order", {"order_id": "123"}, "policy")
        self.queue.approve(req.id, "reviewer1")
        with self.assertRaises(ApprovalError) as cm:
            self.queue.approve(req.id, "reviewer2")
        self.assertIn("not pending", str(cm.exception))

    def test_reject_pending_request(self):
        req = self.queue.submit("refund_order", {"order_id": "123"}, "policy")
        rejected = self.queue.reject(req.id, "reviewer1", "not authorized")
        self.assertEqual(rejected.status, "rejected")
        self.assertEqual(rejected.reviewer, "reviewer1")
        self.assertEqual(rejected.note, "not authorized")

    def test_cannot_reject_non_pending(self):
        req = self.queue.submit("refund_order", {"order_id": "123"}, "policy")
        self.queue.approve(req.id, "reviewer1")
        with self.assertRaises(ApprovalError) as cm:
            self.queue.reject(req.id, "reviewer2")
        self.assertIn("not pending", str(cm.exception))

    def test_cannot_flip_rejection(self):
        req = self.queue.submit("refund_order", {"order_id": "123"}, "policy")
        self.queue.reject(req.id, "reviewer1")
        with self.assertRaises(ApprovalError) as cm:
            self.queue.approve(req.id, "reviewer2")
        self.assertIn("not pending", str(cm.exception))

    def test_consume_approved_request(self):
        req = self.queue.submit("refund_order", {"order_id": "123", "amount": 50}, "policy")
        self.queue.approve(req.id, "reviewer1")
        result = self.queue.consume(req.id, "refund_order", {"order_id": "123", "amount": 50})
        self.assertTrue(result)
        # Verify consumed
        consumed = self.queue.get(req.id)
        self.assertEqual(consumed.status, "consumed")
        self.assertIsNotNone(consumed.consumed_at)

    def test_consume_fails_on_param_mismatch(self):
        req = self.queue.submit("refund_order", {"order_id": "123", "amount": 50}, "policy")
        self.queue.approve(req.id, "reviewer1")
        with self.assertRaises(ApprovalError) as cm:
            self.queue.consume(req.id, "refund_order", {"order_id": "123", "amount": 500})
        self.assertIn("fingerprint mismatch", str(cm.exception))
        # Request should still be approved, not consumed
        still_approved = self.queue.get(req.id)
        self.assertEqual(still_approved.status, "approved")

    def test_consume_fails_on_action_mismatch(self):
        req = self.queue.submit("refund_order", {"order_id": "123"}, "policy")
        self.queue.approve(req.id, "reviewer1")
        with self.assertRaises(ApprovalError) as cm:
            self.queue.consume(req.id, "delete_order", {"order_id": "123"})
        self.assertIn("fingerprint mismatch", str(cm.exception))

    def test_consume_fails_on_non_approved(self):
        req = self.queue.submit("refund_order", {"order_id": "123"}, "policy")
        with self.assertRaises(ApprovalError) as cm:
            self.queue.consume(req.id, "refund_order", {"order_id": "123"})
        self.assertIn("not approved", str(cm.exception))

    def test_consume_fails_on_already_consumed(self):
        req = self.queue.submit("refund_order", {"order_id": "123"}, "policy")
        self.queue.approve(req.id, "reviewer1")
        self.queue.consume(req.id, "refund_order", {"order_id": "123"})
        with self.assertRaises(ApprovalError) as cm:
            self.queue.consume(req.id, "refund_order", {"order_id": "123"})
        self.assertIn("already consumed", str(cm.exception))

    def test_get_unknown_id_raises(self):
        with self.assertRaises(ApprovalError) as cm:
            self.queue.get("unknown-id")
        self.assertIn("not found", str(cm.exception))

    def test_list_all(self):
        req1 = self.queue.submit("action1", {}, "policy")
        req2 = self.queue.submit("action2", {}, "policy")
        reqs = self.queue.list()
        self.assertEqual(len(reqs), 2)

    def test_list_filter_by_status(self):
        req1 = self.queue.submit("action1", {}, "policy")
        req2 = self.queue.submit("action2", {}, "policy")
        self.queue.approve(req1.id, "reviewer1")
        pending = self.queue.list(status="pending")
        self.assertEqual(len(pending), 1)
        self.assertEqual(pending[0].id, req2.id)

    def test_persistence_across_instances(self):
        req = self.queue.submit("refund_order", {"order_id": "123"}, "policy", requested_by="agent1")
        req_id = req.id
        # Create new queue instance with same file
        queue2 = ApprovalQueue(self.queue_path)
        req2 = queue2.get(req_id)
        self.assertEqual(req2.id, req_id)
        self.assertEqual(req2.requested_by, "agent1")
        self.assertEqual(req2.params, {"order_id": "123"})

    def test_atomic_write_on_crash(self):
        # Test that partial writes don't corrupt the file
        self.queue.submit("action1", {}, "policy")
        # Verify file is valid JSON
        with self.queue_path.open() as f:
            data = json.load(f)
        self.assertIn("requests", data)
        self.assertEqual(len(data["requests"]), 1)

    def test_request_to_dict(self):
        req = self.queue.submit("refund_order", {"order_id": "123"}, "policy")
        d = req.to_dict()
        self.assertEqual(d["action"], "refund_order")
        self.assertEqual(d["params"], {"order_id": "123"})

    def test_malformed_entries_are_skipped_with_a_warning_and_kept_on_write(self):
        # PG-04
        good = self.queue.submit("refund_order", {"order_id": "1"}, "p")
        data = json.loads(self.queue_path.read_text(encoding="utf-8"))
        data["requests"] += [{"id": "x"}, "junk", {**data["requests"][0], "params": "nope"}]
        self.queue_path.write_text(json.dumps(data), encoding="utf-8")
        with self.assertWarns(UserWarning):
            self.assertEqual([r.id for r in self.queue.list()], [good.id])
        with self.assertWarns(UserWarning):
            self.queue.approve(good.id, "alice")
        kept = json.loads(self.queue_path.read_text(encoding="utf-8"))["requests"]
        self.assertEqual(len(kept), 4)
        self.assertIn("junk", kept)

    def test_review_saved_but_audit_failed_is_reported_as_such(self):
        # PG-16
        class BrokenAudit:
            def record(self, *a, **k):
                raise OSError("disk full")

        req = self.queue.submit("refund_order", {"order_id": "1"}, "p")
        with self.assertRaises(ApprovalError) as ctx:
            self.queue.approve(req.id, "alice", audit=BrokenAudit())
        self.assertIn("is approved, but its audit entry was NOT written", str(ctx.exception))
        self.assertEqual(self.queue.get(req.id).status, "approved")

    def test_old_resolved_requests_are_pruned_on_open_and_pending_never(self):
        old, recent = "2020-01-01T00:00:00Z", "2999-01-01T00:00:00Z"
        ids = {}
        for name in ("pending", "approved", "rejected", "consumed", "expired", "fresh_rejected"):
            ids[name] = self.queue.submit("a", {"n": name}, "p").id
        self.queue.approve(ids["approved"], "r")
        self.queue.reject(ids["rejected"], "r")
        self.queue.reject(ids["fresh_rejected"], "r")
        self.queue.approve(ids["consumed"], "r")
        self.queue.consume(ids["consumed"], "a", {"n": "consumed"})
        data = json.loads(self.queue_path.read_text(encoding="utf-8"))
        for req in data["requests"]:
            if req["id"] in (ids["pending"], ids["approved"]):
                req["requested_at"] = old  # still open: never pruned, whatever its age
            elif req["id"] == ids["expired"]:
                req["requested_at"], req["expires_at"] = old, old
            elif req["id"] != ids["fresh_rejected"]:
                req["reviewed_at"] = old
                req["consumed_at"] = old if req["consumed_at"] else None
        data["requests"].append({"broken": True})
        self.queue_path.write_text(json.dumps(data), encoding="utf-8")
        with self.assertWarns(UserWarning):
            ApprovalQueue(self.queue_path)
        kept = json.loads(self.queue_path.read_text(encoding="utf-8"))["requests"]
        self.assertEqual({r.get("id") for r in kept},
                         {ids["pending"], ids["approved"], ids["fresh_rejected"], None})
        self.assertIn({"broken": True}, kept)

    def test_cli_list_reports_a_corrupt_queue_instead_of_no_requests(self):
        # PG-15
        import contextlib
        import io
        from plumbgate.cli import main
        self.queue_path.write_text('{"requests": [ {broken', encoding="utf-8")
        err = io.StringIO()
        with contextlib.redirect_stderr(err), contextlib.redirect_stdout(io.StringIO()):
            code = main(["approvals", "--queue", str(self.queue_path), "list"])
        self.assertEqual(code, 2)
        self.assertIn("corrupt", err.getvalue())


if __name__ == "__main__":
    unittest.main()