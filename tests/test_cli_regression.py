"""CLI exit-code and packaging regressions (stdlib unittest only)."""
from __future__ import annotations

import ast
import io
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from plumbgate.approvals import ApprovalQueue
from plumbgate.audit import AuditLog, export_entries
from plumbgate.cli import main

REPO_ROOT = Path(__file__).resolve().parents[1]
POLICY = REPO_ROOT / "policies" / "support-refunds.json"
PASS_TESTS = REPO_ROOT / "policies" / "support-refunds.tests.json"


def run_cli(args: list[str]) -> tuple[int, str, str]:
    """Invoke plumbgate.cli.main with stdout/stderr captured."""
    old_stdout, old_stderr = sys.stdout, sys.stderr
    sys.stdout = io.StringIO()
    sys.stderr = io.StringIO()
    try:
        try:
            code = main(args)
        except SystemExit as exc:
            code = exc.code if isinstance(exc.code, int) else 1
    finally:
        stdout = sys.stdout.getvalue()
        stderr = sys.stderr.getvalue()
        sys.stdout, sys.stderr = old_stdout, old_stderr
    if code is None:
        code = 0
    return int(code), stdout, stderr


class TestCLIExitCodes(unittest.TestCase):
    """Strict check/test exit codes must not drift."""

    def test_check_allow_request_approval_deny(self) -> None:
        self.assertEqual(
            run_cli(["check", "--policy", str(POLICY), "read_order"])[0],
            0,
        )
        self.assertEqual(
            run_cli(["check", "--policy", str(POLICY), "refund_order"])[0],
            3,
        )
        self.assertEqual(
            run_cli(["check", "--policy", str(POLICY), "delete_order"])[0],
            4,
        )

    def test_test_pass_and_fail_exit_codes(self) -> None:
        self.assertEqual(run_cli(["test", str(PASS_TESTS)])[0], 0)

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            policy_path = root / "policy.json"
            policy_path.write_text(POLICY.read_text(encoding="utf-8"), encoding="utf-8")
            fail_tests = root / "fail.tests.json"
            fail_tests.write_text(
                json.dumps(
                    {
                        "policy": "policy.json",
                        "cases": [{"action": "read_order", "expect": "deny"}],
                    }
                ),
                encoding="utf-8",
            )
            self.assertEqual(run_cli(["test", str(fail_tests)])[0], 1)


class TestApprovalsAuditIntegration(unittest.TestCase):
    def test_approve_reject_audit_events_queryable(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            queue_path = root / "queue.json"
            audit_path = root / "audit.jsonl"
            queue = ApprovalQueue(queue_path)
            req_approve = queue.submit("refund_order", {"order_id": "A1"}, "support-refunds")
            req_reject = queue.submit("delete_order", {"order_id": "B2"}, "support-refunds")

            code, _, _ = run_cli(
                [
                    "approvals",
                    "--queue",
                    str(queue_path),
                    "--audit",
                    str(audit_path),
                    "approve",
                    req_approve.id,
                    "--reviewer",
                    "alice",
                    "--note",
                    "ok",
                ]
            )
            self.assertEqual(code, 0)

            code, _, _ = run_cli(
                [
                    "approvals",
                    "--queue",
                    str(queue_path),
                    "--audit",
                    str(audit_path),
                    "reject",
                    req_reject.id,
                    "--reviewer",
                    "bob",
                    "--note",
                    "no",
                ]
            )
            self.assertEqual(code, 0)

            audit = AuditLog(audit_path)
            approved = audit.query(events="approval_approved", newest_first=False)
            rejected = audit.query(events="approval_rejected", newest_first=False)

            self.assertEqual(len(approved), 1)
            self.assertEqual(approved[0]["request_id"], req_approve.id)
            self.assertEqual(approved[0]["reviewer"], "alice")
            self.assertEqual(approved[0].get("note"), "ok")

            self.assertEqual(len(rejected), 1)
            self.assertEqual(rejected[0]["request_id"], req_reject.id)
            self.assertEqual(rejected[0]["reviewer"], "bob")
            self.assertEqual(rejected[0].get("note"), "no")


class TestAuditExportParity(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.audit_path = Path(self.tmp.name) / "audit.jsonl"
        self.audit = AuditLog(self.audit_path)
        self.audit.record(
            "decision",
            action="read_order",
            decision="allow",
            policy="support-refunds",
            request_id="",
            reviewer="",
            outcome="",
            reason="",
        )
        self.audit.record(
            "approval_approved",
            action="refund_order",
            decision="request_approval",
            policy="support-refunds",
            request_id="req-1",
            reviewer="alice",
            outcome="",
            reason="",
            params={"amount": 50},
        )
        self.entries, _ = self.audit._read_entries(warn=False)

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def test_cli_export_matches_export_entries(self) -> None:
        for fmt in ("jsonl", "json", "csv"):
            with self.subTest(fmt=fmt):
                code, cli_out, _ = run_cli(
                    [
                        "audit",
                        "export",
                        "--audit",
                        str(self.audit_path),
                        "--format",
                        fmt,
                    ]
                )
                self.assertEqual(code, 0)
                lib_out = export_entries(self.entries, fmt=fmt, out=io.StringIO())
                self.assertEqual(cli_out, lib_out)


class TestPackagingArtifacts(unittest.TestCase):
    def test_plumbgate_spec_parses_as_python_ast(self) -> None:
        spec_path = REPO_ROOT / "plumbgate.spec"
        source = spec_path.read_text(encoding="utf-8")
        tree = ast.parse(source, filename=str(spec_path))
        self.assertIsInstance(tree, ast.Module)
        self.assertGreaterEqual(len(tree.body), 1)

    def test_build_ps1_exists_with_required_markers(self) -> None:
        build_path = REPO_ROOT / "build.ps1"
        self.assertTrue(build_path.is_file(), "build.ps1 must exist at repo root")
        text = build_path.read_text(encoding="utf-8")
        required = (
            "ErrorActionPreference",
            "unittest",
            "pytest",
            "pyinstaller",
            "PlumbGate.exe",
        )
        for marker in required:
            self.assertIn(marker, text, f"build.ps1 missing marker: {marker!r}")
        self.assertIn("#Requires -Version 5.1", text)


class TestDemoStdoutRegression(unittest.TestCase):
    def test_demo_run_stdout_byte_identical(self) -> None:
        demo_script = REPO_ROOT / "demo" / "run.py"
        result = subprocess.run(
            [sys.executable, str(demo_script)],
            capture_output=True,
            text=False,
        )
        self.assertEqual(result.returncode, 0)
        expected = (
            b"read_order       allow\n"
            b"refund_order     request approval\n"
            b"delete_order     deny\n"
        )
        # Normalize CRLF from Windows console pipes; content must match the three demo lines.
        actual = result.stdout.replace(b"\r\n", b"\n")
        self.assertEqual(actual, expected)
        self.assertEqual(result.stderr.replace(b"\r\n", b"\n"), b"")


if __name__ == "__main__":
    unittest.main()