"""Unit tests for PlumbGate 1.0.0 core API additions."""
from __future__ import annotations

import csv
import json
import tempfile
import unittest
from io import StringIO
from pathlib import Path

from plumbgate.approvals import ApprovalQueue
from plumbgate.audit import AuditLog, export_entries
from plumbgate.policy import (
    Policy,
    PolicyError,
    ValidationIssue,
    run_cases,
    validate_policy_dict,
)


class TestPolicyV1Api(unittest.TestCase):
    def test_to_dict_and_atomic_save_roundtrip(self) -> None:
        policy = Policy.from_dict(
            {
                "name": "refunds",
                "default": "deny",
                "rules": [
                    {"action": "read_order", "decision": "allow"},
                    {
                        "action": "refund_order",
                        "decision": "request_approval",
                        "reason": "needs review",
                        "match": {"currency": "EUR"},
                    },
                ],
            }
        )
        d = policy.to_dict()
        self.assertEqual(d["name"], "refunds")
        self.assertEqual(d["default"], "deny")
        self.assertEqual(len(d["rules"]), 2)
        self.assertNotIn("match", d["rules"][0])
        self.assertEqual(d["rules"][1]["match"], {"currency": "EUR"})

        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp) / "nested" / "policy.json"
            policy.save(target)
            reloaded = Policy.load(target)
            self.assertEqual(reloaded.to_dict(), d)

    def test_validate_policy_dict_valid(self) -> None:
        issues = validate_policy_dict(
            {
                "name": "ok",
                "default": "deny",
                "rules": [
                    {"action": "a", "decision": "allow"},
                    {"action": "b", "decision": "request approval"},
                ],
            }
        )
        self.assertEqual(issues, [])

    def test_validate_policy_dict_reports_all_issues(self) -> None:
        issues = validate_policy_dict(
            {
                "name": "",
                "default": "allow",
                "extra": 1,
                "rules": [
                    {"action": "a", "decision": "invalid", "bogus": True},
                    {"action": "a", "decision": "allow"},
                    {"action": "a", "decision": "deny"},
                ],
            }
        )
        self.assertTrue(all(isinstance(i, ValidationIssue) for i in issues))
        paths = [i.path for i in issues]
        self.assertIn("$.name", paths)
        self.assertIn("$.default", paths)
        self.assertIn("$.extra", paths)
        self.assertIn("$.rules[0].decision", paths)
        self.assertIn("$.rules[0].bogus", paths)
        self.assertIn("$.rules[1].action", paths)

    def test_validate_policy_dict_non_dict(self) -> None:
        issues = validate_policy_dict(["not", "a", "dict"])
        self.assertEqual(len(issues), 1)
        self.assertEqual(issues[0].path, "$")

    def test_run_cases_in_memory(self) -> None:
        policy = Policy.from_dict(
            {
                "name": "p",
                "default": "deny",
                "rules": [{"action": "read", "decision": "allow"}],
            }
        )
        results = run_cases(
            policy,
            [
                {"action": "read", "expect": "allow"},
                {"action": "write", "expect": "allow"},
                {"action": "delete", "expect": "deny"},
            ],
        )
        self.assertEqual([r.passed for r in results], [True, False, True])
        self.assertEqual(results[1].actual, "deny")

        with self.assertRaises(PolicyError):
            run_cases(policy, [{"action": "", "expect": "allow"}])


class TestAuditV1Api(unittest.TestCase):
    def test_query_filters_and_export_entries(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            log_path = Path(tmp) / "audit.jsonl"
            entries = [
                {
                    "ts": "2026-01-01T10:00:00Z",
                    "event": "decision",
                    "action": "read_order",
                    "decision": "allow",
                    "policy": "p1",
                },
                {
                    "ts": "2026-01-02T10:00:00Z",
                    "event": "approval_approved",
                    "action": "refund_order",
                    "decision": "request_approval",
                    "reviewer": "Alice",
                    "params": {"amount": 50},
                },
                {
                    "ts": "2026-01-03T10:00:00Z",
                    "event": "blocked",
                    "action": "delete_order",
                    "decision": "deny",
                    "reason": "no rule",
                },
            ]
            log_path.write_text(
                "\n".join(json.dumps(e) for e in entries) + "\n{bad json\n",
                encoding="utf-8",
            )
            audit = AuditLog(log_path)
            self.assertGreater(audit.mtime(), 0.0)

            all_newest = audit.query()
            self.assertEqual(len(all_newest), 3)
            self.assertEqual(all_newest[0]["action"], "delete_order")

            oldest = audit.query(newest_first=False, limit=2)
            self.assertEqual([e["action"] for e in oldest], ["read_order", "refund_order"])

            by_event = audit.query(events=["approval_approved"])
            self.assertEqual(len(by_event), 1)
            self.assertEqual(by_event[0]["reviewer"], "Alice")

            by_decision = audit.query(decisions="deny")
            self.assertEqual(len(by_decision), 1)
            self.assertEqual(by_decision[0]["action"], "delete_order")

            by_reviewer = audit.query(reviewer="alice")
            self.assertEqual(len(by_reviewer), 1)

            by_text = audit.query(text="refund_order")
            self.assertEqual(len(by_text), 1)

            by_range = audit.query(since="2026-01-02T00:00:00Z", until="2026-01-02T23:59:59Z")
            self.assertEqual(len(by_range), 1)
            self.assertEqual(by_range[0]["action"], "refund_order")

            # Export filtered entries to CSV and JSON
            buf = StringIO()
            export_entries(by_event, fmt="csv", out=buf)
            rows = list(csv.DictReader(StringIO(buf.getvalue())))
            self.assertEqual(len(rows), 1)
            self.assertEqual(rows[0]["reviewer"], "Alice")
            self.assertEqual(json.loads(rows[0]["params"]), {"amount": 50})

            out_json = Path(tmp) / "filtered.json"
            AuditLog.export_entries(by_decision, fmt="json", out=out_json)
            loaded = json.loads(out_json.read_text(encoding="utf-8"))
            self.assertEqual(len(loaded), 1)
            self.assertEqual(loaded[0]["action"], "delete_order")


class TestApprovalQueueV1Api(unittest.TestCase):
    def test_pending_count_mtime_and_audit_hooks(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            q = ApprovalQueue(Path(tmp) / "queue.json")
            audit = AuditLog(Path(tmp) / "audit.jsonl")

            self.assertEqual(q.pending_count(), 0)
            self.assertGreater(q.mtime(), 0.0)

            r1 = q.submit("refund_order", {"amount": 100}, "p")
            r2 = q.submit("delete_order", {"id": "1"}, "p")
            self.assertEqual(q.pending_count(), 2)

            q.approve(r1.id, reviewer="alice", note="looks good", audit=audit)
            self.assertEqual(q.pending_count(), 1)

            q.reject(r2.id, reviewer="bob", note="too risky", audit=audit)
            self.assertEqual(q.pending_count(), 0)

            events = audit.query(newest_first=False)
            self.assertEqual(len(events), 2)
            self.assertEqual(events[0]["event"], "approval_approved")
            self.assertEqual(events[0]["reviewer"], "alice")
            self.assertEqual(events[0]["note"], "looks good")
            self.assertEqual(events[0]["request_id"], r1.id)

            self.assertEqual(events[1]["event"], "approval_rejected")
            self.assertEqual(events[1]["reviewer"], "bob")
            self.assertEqual(events[1]["note"], "too risky")
            self.assertEqual(events[1]["request_id"], r2.id)


if __name__ == "__main__":
    unittest.main()
