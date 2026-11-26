"""Templates and batch simulation (core, stdlib only)."""
from __future__ import annotations

import csv
import io
import json
import tempfile
import unittest
from pathlib import Path

from plumbgate.batch import export_batch_csv, load_tool_calls, parse_tool_calls, simulate_batch
from plumbgate.policy import Policy, run_cases, validate_policy_dict
from plumbgate.templates import get_template, list_templates


class TestTemplates(unittest.TestCase):
    def test_three_templates_are_valid_default_deny_and_pass_their_cases(self):
        templates = list_templates()
        self.assertEqual([t.id for t in templates], ["support-refunds", "infra-guardrails", "data-export"])
        for t in templates:
            with self.subTest(t.id):
                self.assertEqual(validate_policy_dict(t.policy), [])
                policy = Policy.from_dict(t.policy_copy())
                self.assertEqual(policy.evaluate("never_listed_action").decision, "deny")
                results = run_cases(policy, t.cases_copy())
                self.assertTrue(results)
                self.assertTrue(all(r.passed for r in results), [r.to_dict() for r in results if not r.passed])

    def test_copies_are_independent(self):
        t = get_template("support-refunds")
        t.policy_copy()["rules"].clear()
        self.assertTrue(get_template("support-refunds").policy["rules"])

    def test_unknown_template(self):
        with self.assertRaises(KeyError):
            get_template("nope")


LOG = "\n".join(
    [
        json.dumps({"tool": "read_order", "arguments": {"order_id": "A1"}}),
        json.dumps({"action": "refund_order", "params": {"amount": 5}}),
        json.dumps({"name": "delete_order", "args": {}}),
        "",
        "{not json",
        "[1, 2]",
        json.dumps({"params": {}}),
        json.dumps({"action": "x", "params": [1]}),
        json.dumps({"action": "=cmd", "params": "{\"a\": 1}"}),
    ]
)


class TestBatch(unittest.TestCase):
    def setUp(self):
        self.policy = Policy.from_dict(get_template("support-refunds").policy_copy())

    def test_parse_variants_and_skips(self):
        calls, skipped = parse_tool_calls(LOG)
        self.assertEqual([c.action for c in calls], ["read_order", "refund_order", "delete_order", "=cmd"])
        self.assertEqual(calls[3].params, {"a": 1})
        self.assertEqual([n for n, _ in skipped], [5, 6, 7, 8])

    def test_simulation_counts_and_rows(self):
        calls, skipped = parse_tool_calls(LOG)
        result = simulate_batch(self.policy, calls, skipped)
        self.assertEqual(result.counts, {"allow": 1, "request_approval": 1, "deny": 2})
        self.assertEqual(result.by_action()["refund_order"]["request_approval"], 1)
        self.assertEqual(result.rows[0].line, 1)
        self.assertEqual(result.rows[3].decision, "deny")  # unlisted => default deny
        self.assertEqual(len(result.skipped), 4)

    def test_csv_export_neutralises_formulas(self):
        calls, skipped = parse_tool_calls(LOG)
        result = simulate_batch(self.policy, calls, skipped)
        out = Path(tempfile.mkdtemp()) / "sub" / "r.csv"
        text = export_batch_csv(result, out)
        self.assertEqual(out.read_bytes().decode("utf-8"), text)
        rows = list(csv.DictReader(io.StringIO(text)))
        self.assertEqual(len(rows), 4)
        self.assertEqual(rows[1]["decision"], "request_approval")
        self.assertEqual(rows[3]["action"], "'=cmd")
        self.assertEqual(json.loads(rows[0]["params"]), {"order_id": "A1"})

    def test_load_from_file_and_empty(self):
        path = Path(tempfile.mkdtemp()) / "log.jsonl"
        path.write_text("", encoding="utf-8")
        calls, skipped = load_tool_calls(path)
        self.assertEqual((calls, skipped), ([], []))
        self.assertEqual(simulate_batch(self.policy, []).counts, {"allow": 0, "request_approval": 0, "deny": 0})


if __name__ == "__main__":
    unittest.main()
