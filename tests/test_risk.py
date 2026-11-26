"""Unit tests for plumbgate.risk heuristics."""
from __future__ import annotations

import unittest

from plumbgate.risk import Risk, assess


class TestRiskAssess(unittest.TestCase):
    def test_low_risk_action(self) -> None:
        r = assess("read_order", {"order_id": "ORD-123"})
        self.assertIsInstance(r, Risk)
        self.assertEqual(r.level, "low")
        self.assertEqual(r.reasons, [])

    def test_high_risk_keywords(self) -> None:
        for action in (
            "delete_order",
            "drop_table",
            "exec_shell",
            "admin_override",
            "transfer_funds",
            "payment_capture",
        ):
            r = assess(action, {})
            self.assertEqual(r.level, "high", f"expected high for {action}")
            self.assertTrue(r.reasons)

    def test_medium_risk_refund(self) -> None:
        r = assess("refund_order", {"order_id": "123", "amount": 25})
        self.assertEqual(r.level, "medium")
        self.assertTrue(any("refund" in reason for reason in r.reasons))

    def test_large_amount_escalates_to_high(self) -> None:
        r = assess("refund_order", {"amount": 2500})
        self.assertEqual(r.level, "high")
        self.assertTrue(any("amount" in reason for reason in r.reasons))

    def test_elevated_amount_is_medium(self) -> None:
        r = assess("create_invoice", {"amount": 250})
        self.assertEqual(r.level, "medium")
        self.assertTrue(any("amount" in reason for reason in r.reasons))

    def test_wildcard_params_are_high(self) -> None:
        for params in (
            {"path": "*"},
            {"scope": "all"},
            {"target": "/var/../etc"},
            {"filter": {"glob": "*.json"}},
        ):
            r = assess("list_items", params)
            self.assertEqual(r.level, "high", f"expected high for {params}")
            self.assertTrue(any("wildcard" in reason for reason in r.reasons))

    def test_force_flag_is_medium(self) -> None:
        r = assess("sync_cache", {"force": True})
        self.assertEqual(r.level, "medium")
        self.assertTrue(any("force" in reason for reason in r.reasons))

    def test_to_dict(self) -> None:
        r = assess("delete_user", {"id": "*"})
        d = r.to_dict()
        self.assertEqual(d["level"], "high")
        self.assertIsInstance(d["reasons"], list)
        self.assertGreaterEqual(len(d["reasons"]), 2)


if __name__ == "__main__":
    unittest.main()
