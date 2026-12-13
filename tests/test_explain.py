"""`Policy.explain` and `plumbgate check --explain`, the type hint, and friendlier file errors."""
from __future__ import annotations

import contextlib
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path

from plumbgate.cli import main
from plumbgate.policy import Policy

POLICY = {
    "name": "t",
    "default": "deny",
    "rules": [
        {"action": "refund", "match": {"account": "007"}, "decision": "deny", "reason": "frozen"},
        {"action": "refund", "decision": "request_approval", "reason": "review",
         "params": {"account": {"type": "string"}, "amount": {"type": "number", "max": 500}}},
        {"action": "read", "decision": "allow"},
        {"action": "lookup", "match": {"scope": "own"}, "decision": "allow"},
        {"action": "export", "decision": "allow", "params": {"fmt": {"enum": ["csv"]}}},
    ],
}


def cli(args: list[str]) -> tuple[int, str, str]:
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        try:
            code = main(args)
        except SystemExit as e:
            code = e.code
    return code, out.getvalue(), err.getvalue()


class ExplainTests(unittest.TestCase):
    def setUp(self):
        self.policy = Policy.from_dict(POLICY)

    def test_decision_is_always_evaluates(self):
        calls = [("refund", {"account": "007"}), ("refund", {"account": "1", "amount": 9}),
                 ("refund", {"account": "1", "amount": 9000}), ("read", {}), ("lookup", {"scope": "all"}),
                 ("export", {"fmt": "csv"}), ("nuke", {})]
        for action, params in calls:
            self.assertEqual(self.policy.explain(action, params)[0], self.policy.evaluate(action, params))

    def test_trace_names_skipped_and_selected_rules(self):
        _, trace, _ = self.policy.explain("refund", {"account": "1", "amount": 9})
        self.assertIn("rule 0: skipped", trace[0])
        self.assertIn("account='007' (call has '1')", trace[0])
        self.assertEqual(trace[1], "rule 1: selected -> request_approval (review)")

    def test_trace_says_when_the_params_schema_turns_a_rule_into_deny(self):
        decision, trace, warnings = self.policy.explain("refund", {"account": "1", "amount": 9000})
        self.assertEqual(decision.decision, "deny")
        self.assertIn("instead of request_approval", trace[-1])
        self.assertEqual(warnings, [])

    def test_default_deny(self):
        decision, trace, warnings = self.policy.explain("nuke", {})
        self.assertIsNone(decision.rule_index)
        self.assertEqual(trace, ["no rule selected: default deny"])
        self.assertEqual(warnings, [])

    def test_unconstrained_allow_is_warned(self):
        _, _, warnings = self.policy.explain("read", {"anything": 1})
        self.assertIn("any parameters and values are allowed", warnings[0])
        self.assertIn("plumbgate run", warnings[1])

    def test_match_only_allow_names_the_checked_keys(self):
        _, _, warnings = self.policy.explain("lookup", {"scope": "own"})
        self.assertIn("only scope is checked", warnings[0])

    def test_allow_with_a_schema_only_gets_the_run_note(self):
        _, _, warnings = self.policy.explain("export", {"fmt": "csv"})
        self.assertEqual(len(warnings), 1)
        self.assertIn("plumbgate run", warnings[0])


class CheckCliTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.path = Path(self.tmp.name) / "p.json"
        self.path.write_text(json.dumps(POLICY), encoding="utf-8")

    def tearDown(self):
        self.tmp.cleanup()

    def test_explain_prints_trace_and_warning_and_keeps_exit_code(self):
        code, out, _ = cli(["check", "--policy", str(self.path), "read", "--explain"])
        self.assertEqual(code, 0)
        self.assertIn("rule 2: selected -> allow", out)
        self.assertIn("warning: rule 2 allows 'read' without a 'params' schema", out)
        code, out, _ = cli(["check", "--policy", str(self.path), "refund", "--param", "account=007", "--explain"])
        self.assertEqual(code, 1)
        self.assertIn("rule 0: selected -> deny (frozen)", out)

    def test_without_explain_output_is_unchanged(self):
        code, out, _ = cli(["check", "--policy", str(self.path), "read"])
        self.assertEqual(code, 0)
        self.assertEqual(out.strip().splitlines(), ["read             allow  ()"])

    def test_string_param_failing_a_number_type_gets_a_hint(self):
        code, _, err = cli(["check", "--policy", str(self.path), "refund",
                            "--param", "account=1", "--param", "amount=40"])
        self.assertEqual(code, 1)
        self.assertIn("hint: --param amount=... is always a string; use --param-json amount=40", err)
        code, _, err = cli(["check", "--policy", str(self.path), "refund",
                            "--param", "account=1", "--param-json", "amount=40"])
        self.assertEqual(code, 4)
        self.assertNotIn("hint:", err)

    def test_run_denied_for_a_string_number_gets_the_hint(self):
        tmp = Path(self.tmp.name)
        code, _, err = cli(["run", "--policy", str(self.path), "--queue", str(tmp / "q.json"),
                            "--audit", str(tmp / "a.jsonl"), "refund", "--param", "account=1",
                            "--param", "amount=40", "--", sys.executable, "-c", "pass"])
        self.assertEqual(code, 1)
        self.assertIn("hint: --param amount=", err)

    def test_missing_and_invalid_policy_files_name_the_file(self):
        code, _, err = cli(["check", "--policy", str(Path(self.tmp.name) / "nope.json"), "read"])
        self.assertEqual(code, 2)
        self.assertIn("error: file not found:", err)
        self.assertIn("nope.json", err)
        self.path.write_text("{bad", encoding="utf-8")
        code, _, err = cli(["lint", str(self.path)])
        self.assertEqual(code, 2)
        self.assertIn(f"{self.path}: not valid JSON", err)

    def test_help_has_examples(self):
        code, out, _ = cli(["--help"])
        self.assertEqual(code, 0)
        self.assertIn("examples:", out)
        self.assertIn("plumbgate demo", out)
        self.assertIn("4 held for approval", out)


if __name__ == "__main__":
    unittest.main()
