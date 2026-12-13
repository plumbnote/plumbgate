"""Tests for audit module."""
from __future__ import annotations

import csv
import json
import tempfile
import unittest
from io import StringIO
from pathlib import Path

from plumbgate.audit import AuditLog


class TestAuditLog(unittest.TestCase):
    """Test AuditLog functionality."""

    def setUp(self):
        self.tmpdir = tempfile.TemporaryDirectory()
        self.audit_path = Path(self.tmpdir.name) / "audit.log"
        self.audit = AuditLog(self.audit_path)

    def tearDown(self):
        self.tmpdir.cleanup()

    def test_record_appends_line(self):
        self.audit.record("test_event", action="foo", decision="allow")
        with self.audit_path.open() as f:
            lines = f.readlines()
        self.assertEqual(len(lines), 1)
        entry = json.loads(lines[0])
        self.assertEqual(entry["event"], "test_event")
        self.assertEqual(entry["action"], "foo")
        self.assertEqual(entry["decision"], "allow")
        self.assertIn("ts", entry)

    def test_multiple_records(self):
        self.audit.record("event1", action="a")
        self.audit.record("event2", action="b")
        with self.audit_path.open() as f:
            lines = f.readlines()
        self.assertEqual(len(lines), 2)

    def test_export_jsonl(self):
        self.audit.record("event1", action="a")
        self.audit.record("event2", action="b")
        out = StringIO()
        malformed = self.audit.export(fmt="jsonl", out=out)
        self.assertEqual(malformed, 0)
        lines = out.getvalue().strip().split("\n")
        self.assertEqual(len(lines), 2)
        for line in lines:
            json.loads(line)  # Should not raise

    def test_export_json(self):
        self.audit.record("event1", action="a")
        self.audit.record("event2", action="b")
        out = StringIO()
        malformed = self.audit.export(fmt="json", out=out)
        self.assertEqual(malformed, 0)
        data = json.loads(out.getvalue())
        self.assertIsInstance(data, list)
        self.assertEqual(len(data), 2)

    def test_export_csv(self):
        self.audit.record("decision", action="read_order", decision="allow", policy="test", request_id="", reviewer="", outcome="", reason="")
        self.audit.record("decision", action="refund_order", decision="request_approval", policy="test", request_id="req1", reviewer="", outcome="", reason="")
        out = StringIO()
        malformed = self.audit.export(fmt="csv", out=out)
        self.assertEqual(malformed, 0)
        lines = out.getvalue().strip().split("\n")
        self.assertGreaterEqual(len(lines), 3)  # header + 2 rows
        reader = csv.DictReader(lines)
        rows = list(reader)
        self.assertEqual(len(rows), 2)
        self.assertEqual(rows[0]["action"], "read_order")
        self.assertEqual(rows[1]["action"], "refund_order")
        # Check fixed columns exist
        for row in rows:
            for col in ["ts", "event", "action", "decision", "policy", "request_id", "reviewer", "outcome", "reason", "params"]:
                self.assertIn(col, row)

    def test_export_csv_params_as_json(self):
        self.audit.record("decision", action="refund", params={"order_id": "123", "amount": 50})
        out = StringIO()
        self.audit.export(fmt="csv", out=out)
        lines = out.getvalue().strip().split("\n")
        reader = csv.DictReader(lines)
        rows = list(reader)
        params = json.loads(rows[0]["params"])
        self.assertEqual(params["order_id"], "123")
        self.assertEqual(params["amount"], 50)

    def test_malformed_line_tolerance(self):
        # Write a malformed line directly
        with self.audit_path.open("w") as f:
            f.write('{"valid": "json"}\n')
            f.write('not valid json\n')
            f.write('{"also": "valid"}\n')
        out = StringIO()
        malformed = self.audit.export(fmt="json", out=out)
        self.assertEqual(malformed, 1)
        data = json.loads(out.getvalue())
        self.assertEqual(len(data), 2)

    def test_malformed_line_warning_printed(self):
        with self.audit_path.open("w") as f:
            f.write('bad line\n')
        out = StringIO()
        # Capture stderr
        import sys
        old_stderr = sys.stderr
        sys.stderr = StringIO()
        try:
            self.audit.export(fmt="json", out=out)
            stderr_output = sys.stderr.getvalue()
        finally:
            sys.stderr = old_stderr
        self.assertIn("malformed line", stderr_output)

    def test_empty_file_export(self):
        out = StringIO()
        malformed = self.audit.export(fmt="json", out=out)
        self.assertEqual(malformed, 0)
        data = json.loads(out.getvalue())
        self.assertEqual(data, [])

    def test_export_to_file(self):
        self.audit.record("event1", action="a")
        out_path = Path(self.tmpdir.name) / "export.json"
        malformed = self.audit.export(fmt="json", out=out_path)
        self.assertEqual(malformed, 0)
        with out_path.open() as f:
            data = json.load(f)
        self.assertEqual(len(data), 1)

    def test_invalid_format_raises(self):
        with self.assertRaises(ValueError) as cm:
            self.audit.export(fmt="xml")
        self.assertIn("unknown format", str(cm.exception))

    def test_record_with_various_field_types(self):
        self.audit.record("complex", num=42, flag=True, none_val=None, nested={"a": 1}, list_val=[1, 2, 3])
        with self.audit_path.open() as f:
            entry = json.loads(f.readline())
        self.assertEqual(entry["num"], 42)
        self.assertEqual(entry["flag"], True)
        self.assertIsNone(entry["none_val"])
        self.assertEqual(entry["nested"], {"a": 1})
        self.assertEqual(entry["list_val"], [1, 2, 3])


if __name__ == "__main__":
    unittest.main()


class TestMarkdownExport(unittest.TestCase):
    def test_markdown_escapes_pipes_and_newlines(self):
        from plumbgate.audit import export_entries

        out = Path(tempfile.mkdtemp()) / "r.md"
        text = export_entries(
            [{"ts": "t", "event": "decision", "action": "a|b", "reason": "x\ny", "params": {"k": "v|w"}}],
            fmt="md",
            out=out,
        )
        self.assertEqual(out.read_text(encoding="utf-8"), text)
        self.assertIn("1 entry.", text)
        self.assertIn("a\\|b", text)
        self.assertIn("x y", text)
        self.assertEqual(len([ln for ln in text.splitlines() if ln.startswith("|")]), 3)

    def test_markdown_empty(self):
        from plumbgate.audit import export_entries

        text = export_entries([], fmt="md", out=Path(tempfile.mkdtemp()) / "e.md")
        self.assertIn("0 entries.", text)

    def test_cli_md_format(self):
        from plumbgate import cli

        d = Path(tempfile.mkdtemp())
        AuditLog(d / "a.jsonl").record("decision", action="x", decision="allow")
        argv = ["audit", "export", "--audit", str(d / "a.jsonl"), "--format", "md", "--out", str(d / "o.md")]
        self.assertEqual(cli.main(argv), 0)
        self.assertIn("| decision |", (d / "o.md").read_text(encoding="utf-8"))

    def test_csv_export_neutralises_formulas(self):
        # PG-05: agent-controlled text must not become a live spreadsheet formula.
        import csv
        import io
        from plumbgate.audit import export_entries

        evil = '=HYPERLINK("http://evil.example","click")'
        entries = [{"event": "decision", "action": evil, "reason": "+1", "decision": "deny",
                    "params": {"a": "x"}}, {"event": "decision", "action": "\tcmd", "reason": "@SUM(A1)"}]
        text = export_entries(entries, fmt="csv", out=io.StringIO())
        rows = list(csv.DictReader(io.StringIO(text)))
        self.assertEqual(rows[0]["action"], "'" + evil)
        self.assertEqual((rows[0]["reason"], rows[1]["action"], rows[1]["reason"]), ("'+1", "'\tcmd", "'@SUM(A1)"))
        self.assertEqual(rows[0]["decision"], "deny")
