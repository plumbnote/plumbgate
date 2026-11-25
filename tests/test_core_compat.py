"""Stdlib compatibility guards and core API edge-case coverage (no PySide6)."""
from __future__ import annotations

import json
import re
import tempfile
import unittest
from pathlib import Path

from plumbgate.audit import AuditLog
from plumbgate.policy import Policy, PolicyError, run_cases, validate_policy_dict
from plumbgate.providers import load_provider_metadata
from plumbgate.risk import assess

REPO_ROOT = Path(__file__).resolve().parents[1]
PLUMBGATE_PKG = REPO_ROOT / "plumbgate"

FORBIDDEN_GUI_IMPORT_RE = re.compile(
    r"(?i)^\s*(?:from|import)\s+(?:PySide6|PyQt[56]|PySide2|PySide)\b"
)
FUTURE_ANNOTATIONS = "from __future__ import annotations"


class TestCorePackageCompat(unittest.TestCase):
    """Core plumbgate/*.py modules stay stdlib-only and 3.8-friendly."""

    def test_core_modules_have_future_annotations_and_no_qt_imports(self) -> None:
        modules = sorted(PLUMBGATE_PKG.glob("*.py"))
        self.assertGreater(len(modules), 0, "expected plumbgate/*.py modules")
        for path in modules:
            source = path.read_text(encoding="utf-8")
            self.assertIn(
                FUTURE_ANNOTATIONS,
                source,
                f"{path.name} must use {FUTURE_ANNOTATIONS!r} for Python 3.8",
            )
            for line_no, line in enumerate(source.splitlines(), 1):
                if FORBIDDEN_GUI_IMPORT_RE.search(line):
                    self.fail(f"{path.name}:{line_no} imports Qt/PySide: {line.strip()!r}")
                lowered = line.lower()
                if "pyside6" in lowered or "pyqt" in lowered:
                    if "import" in lowered or "from " in lowered:
                        self.fail(f"{path.name}:{line_no} references GUI stack: {line.strip()!r}")


class TestValidatePolicyDictEdgeCases(unittest.TestCase):
    def test_empty_rules_list_is_valid(self) -> None:
        issues = validate_policy_dict({"name": "empty", "default": "deny", "rules": []})
        self.assertEqual(issues, [])

    def test_missing_rules_key(self) -> None:
        issues = validate_policy_dict({"name": "x", "default": "deny"})
        paths = [i.path for i in issues]
        self.assertIn("$.rules", paths)
        self.assertTrue(any("must be a list" in i.message for i in issues))

    def test_nested_match_non_primitive(self) -> None:
        issues = validate_policy_dict(
            {
                "name": "m",
                "default": "deny",
                "rules": [
                    {"action": "a", "decision": "allow", "match": {"scope": {"nested": 1}}},
                ],
            }
        )
        self.assertTrue(
            any(i.path == "$.rules[0].match.scope" and "primitives" in i.message for i in issues)
        )

    def test_non_string_match_keys(self) -> None:
        # Empty action skips duplicate-detection json.dumps (mixed match key types are not JSON-serializable).
        issues = validate_policy_dict(
            {
                "name": "m",
                "default": "deny",
                "rules": [
                    {"action": "", "decision": "allow", "match": {1: "EUR"}},
                ],
            }
        )
        self.assertTrue(
            any("match keys must be strings" in i.message for i in issues)
        )


class TestRunCasesEdgeCases(unittest.TestCase):
    def setUp(self) -> None:
        self.policy = Policy.from_dict(
            {
                "name": "match-demo",
                "default": "deny",
                "rules": [
                    {"action": "refund", "decision": "allow", "match": {"currency": "EUR"}},
                    {
                        "action": "refund",
                        "decision": "request_approval",
                        "match": {"currency": "USD"},
                    },
                    {"action": "audit", "decision": "request approval"},
                ],
            }
        )

    def test_params_matching_selects_correct_rule(self) -> None:
        results = run_cases(
            self.policy,
            [
                {"action": "refund", "params": {"currency": "EUR"}, "expect": "allow"},
                {"action": "refund", "params": {"currency": "USD"}, "expect": "request_approval"},
                {"action": "refund", "params": {"currency": "GBP"}, "expect": "deny"},
            ],
        )
        self.assertTrue(all(r.passed for r in results))
        self.assertEqual([r.actual for r in results], ["allow", "request_approval", "deny"])

    def test_legacy_request_approval_expect(self) -> None:
        results = run_cases(
            self.policy,
            [{"action": "audit", "expect": "request approval"}],
        )
        self.assertEqual(len(results), 1)
        self.assertTrue(results[0].passed)
        self.assertEqual(results[0].actual, "request_approval")


class TestAuditQueryEdgeCases(unittest.TestCase):
    def test_missing_file_returns_empty(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            log = AuditLog(Path(tmp) / "missing.jsonl")
            self.assertEqual(log.query(), [])

    def test_empty_file_returns_empty(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "audit.jsonl"
            path.write_text("", encoding="utf-8")
            log = AuditLog(path)
            self.assertEqual(log.query(), [])

    def test_invalid_since_until_do_not_crash(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "audit.jsonl"
            path.write_text(
                json.dumps(
                    {
                        "ts": "2026-06-01T12:00:00Z",
                        "event": "decision",
                        "action": "read_order",
                        "decision": "allow",
                    }
                )
                + "\n",
                encoding="utf-8",
            )
            log = AuditLog(path)
            got = log.query(since="not-a-date", until="also-bad")
            self.assertEqual(len(got), 1)
            self.assertEqual(got[0]["action"], "read_order")

    def test_limit_zero_returns_empty(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "audit.jsonl"
            path.write_text(
                json.dumps({"event": "decision", "action": "a", "decision": "allow"}) + "\n",
                encoding="utf-8",
            )
            log = AuditLog(path)
            self.assertEqual(log.query(limit=0), [])

    def test_case_insensitive_text_search(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "audit.jsonl"
            path.write_text(
                json.dumps(
                    {
                        "event": "approval_approved",
                        "action": "Refund_Order",
                        "decision": "request_approval",
                        "reviewer": "Alice",
                    }
                )
                + "\n",
                encoding="utf-8",
            )
            log = AuditLog(path)
            hits = log.query(text="REFUND_ORDER")
            self.assertEqual(len(hits), 1)
            self.assertEqual(hits[0]["action"], "Refund_Order")


class TestProvidersEdgeCases(unittest.TestCase):
    def test_non_utf8_file_returns_empty(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "providers.json"
            path.write_bytes(b"\xff\xfe{\x00n\x00o\x00t\x00-\x00u\x00t\x00f\x008\x00")
            self.assertEqual(load_provider_metadata(path), [])

    def test_corrupt_json_returns_empty(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "providers.json"
            path.write_text("{broken", encoding="utf-8")
            self.assertEqual(load_provider_metadata(path), [])

    def test_non_object_json_root_returns_empty(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            p_int = Path(tmp) / "int.json"
            p_int.write_text("42", encoding="utf-8")
            p_str = Path(tmp) / "str.json"
            p_str.write_text('"just-a-string"', encoding="utf-8")
            self.assertEqual(load_provider_metadata(p_int), [])
            self.assertEqual(load_provider_metadata(p_str), [])

    def test_secret_key_markers_stripped(self) -> None:
        payload = [
            {
                "id": "p1",
                "name": "Provider",
                "bearer": "Bearer secret-token",
                "private_key": "-----BEGIN PRIVATE KEY-----",
                "auth_header": "Basic abc",
                "apikey": "key-should-drop",
                "default_model": "m1",
            }
        ]
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "providers.json"
            path.write_text(json.dumps(payload), encoding="utf-8")
            items = load_provider_metadata(path)
            self.assertEqual(len(items), 1)
            blob = json.dumps(items[0].to_dict())
            for secret in (
                "secret-token",
                "PRIVATE KEY",
                "Basic abc",
                "key-should-drop",
            ):
                self.assertNotIn(secret, blob)


class TestRiskAssessEdgeCases(unittest.TestCase):
    def test_bool_amount_not_large_number(self) -> None:
        r = assess("create_invoice", {"amount": True, "enabled": True})
        self.assertEqual(r.level, "low")
        self.assertFalse(any("numeric parameter" in reason for reason in r.reasons))

    def test_negative_large_amount_escalates(self) -> None:
        r = assess("refund_order", {"amount": -2500})
        self.assertEqual(r.level, "high")
        self.assertTrue(any("amount" in reason for reason in r.reasons))

    def test_empty_action_is_low_risk(self) -> None:
        r = assess("", {})
        self.assertEqual(r.level, "low")
        self.assertEqual(r.reasons, [])


if __name__ == "__main__":
    unittest.main()