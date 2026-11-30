"""Tests for policy diff and the `simulate` / `diff` / `--version` CLI commands."""
from __future__ import annotations

import contextlib
import io
import json
import tempfile
import unittest
from pathlib import Path

import plumbgate
from plumbgate.batch import parse_tool_calls
from plumbgate.cli import main
from plumbgate.diff import diff_policies, format_diff
from plumbgate.policy import Policy

OLD = {
    "name": "p",
    "rules": [
        {"action": "read_order", "decision": "allow"},
        {"action": "refund_order", "decision": "allow", "match": {"currency": "EUR"}},
        {"action": "refund_order", "decision": "request_approval", "reason": "review"},
        {"action": "delete_order", "decision": "deny"},
    ],
}
NEW = {
    "name": "p",
    "rules": [
        {"action": "read_order", "decision": "allow"},
        {"action": "refund_order", "decision": "allow", "match": {"currency": "EUR"}},
        {"action": "refund_order", "decision": "deny", "reason": "review"},
        {"action": "export_orders", "decision": "request_approval"},
    ],
}
CALLS = "\n".join([
    '{"action": "read_order", "params": {"id": 1}}',
    '{"tool": "refund_order", "arguments": {"currency": "USD"}}',
    '{"action": "refund_order", "params": {"currency": "EUR"}}',
    "not json",
    '{"name": "export_orders"}',
])


def _run(*argv: str) -> tuple[int, str]:
    out = io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(io.StringIO()):
        code = main(list(argv))
    return code, out.getvalue()


class TestDiffPolicies(unittest.TestCase):
    def test_rule_changes(self) -> None:
        result = diff_policies(Policy.from_dict(OLD), Policy.from_dict(NEW))
        kinds = {(c.kind, c.action) for c in result.rules}
        self.assertEqual(kinds, {("changed", "refund_order"), ("removed", "delete_order"), ("added", "export_orders")})
        self.assertFalse(result.reordered)
        text = format_diff(result)
        self.assertIn("~ refund_order  request_approval -> deny", text)
        self.assertIn("- delete_order  deny", text)
        self.assertIn("+ export_orders  request_approval", text)

    def test_identical_and_reordered(self) -> None:
        same = diff_policies(Policy.from_dict(OLD), Policy.from_dict(OLD))
        self.assertFalse(same.changed)
        self.assertEqual(format_diff(same), "no differences")
        flipped = dict(OLD, rules=list(reversed(OLD["rules"])))
        self.assertTrue(diff_policies(Policy.from_dict(OLD), Policy.from_dict(flipped)).reordered)

    def test_decision_changes_over_calls(self) -> None:
        calls, skipped = parse_tool_calls(CALLS)
        self.assertEqual(skipped, [(4, "not valid JSON")])
        result = diff_policies(Policy.from_dict(OLD), Policy.from_dict(NEW), calls)
        changes = [(d.line, d.old, d.new) for d in result.decisions]
        self.assertEqual(changes, [(2, "request_approval", "deny"), (5, "deny", "request_approval")])


class TestCliDiffSimulate(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        root = Path(self.tmp.name)
        self.old = root / "old.json"
        self.new = root / "new.json"
        self.calls = root / "calls.jsonl"
        self.old.write_text(json.dumps(OLD), encoding="utf-8")
        self.new.write_text(json.dumps(NEW), encoding="utf-8")
        self.calls.write_text(CALLS, encoding="utf-8")
        self.root = root

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def test_version(self) -> None:
        out = io.StringIO()
        with contextlib.redirect_stdout(out), self.assertRaises(SystemExit) as ctx:
            main(["--version"])
        self.assertEqual(ctx.exception.code, 0)
        self.assertEqual(out.getvalue().strip(), f"plumbgate {plumbgate.__version__}")

    def test_diff_exit_codes(self) -> None:
        self.assertEqual(_run("diff", str(self.old), str(self.old))[0], 0)
        code, out = _run("diff", str(self.old), str(self.new), "--calls", str(self.calls))
        self.assertEqual(code, 1)
        self.assertIn("2 call(s) change decision", out)

    def test_simulate_table_csv_and_fail_on(self) -> None:
        csv_path = self.root / "out" / "result.csv"
        code, out = _run("simulate", "--policy", str(self.old), str(self.calls), "--csv", str(csv_path))
        self.assertEqual(code, 0)
        self.assertRegex(out, r"TOTAL\s+2\s+1\s+1")
        self.assertEqual(len(csv_path.read_text(encoding="utf-8").splitlines()), 5)
        self.assertEqual(_run("simulate", "--policy", str(self.old), str(self.calls), "--fail-on", "deny")[0], 1)
        only_allowed = self.root / "ok.jsonl"
        only_allowed.write_text('{"action": "read_order"}\n', encoding="utf-8")
        self.assertEqual(_run("simulate", "--policy", str(self.old), str(only_allowed), "--fail-on", "request_approval")[0], 0)


if __name__ == "__main__":
    unittest.main()
