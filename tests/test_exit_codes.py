"""Exit codes (README, "Exit codes"): 0 ok, 1 denied / found something, 2 usage or input error,
3 runtime error, 4 held for approval (PlumbGate only), 130 interrupted. `run` passes the
wrapped command's own code through."""

import contextlib
import io
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from plumbgate import cli  # noqa: E402
from plumbgate.cli import main  # noqa: E402

POLICY = Path(__file__).resolve().parents[1] / "examples" / "support-refunds" / "support-refunds.json"


class ExitCodeTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.tmp = Path(self._tmp.name)

    def tearDown(self):
        self._tmp.cleanup()

    def cli(self, *argv):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            try:
                code = main(list(argv))
            except SystemExit as e:  # argparse
                code = e.code
        return code, out.getvalue(), err.getvalue()

    def run_cmd(self, action, *command, extra=()):
        return self.cli("run", "--policy", str(POLICY), "--queue", str(self.tmp / "q.json"),
                        "--audit", str(self.tmp / "a.jsonl"), *extra, action, "--", *command)

    # 0
    def test_allowed_check_exits_0(self):
        self.assertEqual(self.cli("check", "--policy", str(POLICY), "read_order", "--param", "order_id=A-1001")[0], 0)

    # 1
    def test_denied_exits_1(self):
        self.assertEqual(self.cli("check", "--policy", str(POLICY), "delete_customer")[0], 1)
        code, _, err = self.run_cmd("delete_customer", sys.executable, "-c", "pass")
        self.assertEqual(code, 1)
        self.assertIn("[ENFORCED]", err)

    # 4
    def test_held_for_approval_exits_4(self):
        args = ("refund_order", "--param", "order_id=A-1001", "--param-json", "amount=40")
        self.assertEqual(self.cli("check", "--policy", str(POLICY), *args)[0], 4)
        code, out, err = self.cli("run", "--policy", str(POLICY), "--queue", str(self.tmp / "q.json"),
                                  "--audit", str(self.tmp / "a.jsonl"), *args, "--", sys.executable, "-c", "pass")
        self.assertEqual(code, 4, err)
        self.assertEqual(len(out.strip()), 32)

    # 2
    def test_usage_and_input_errors_exit_2(self):
        bad = self.tmp / "tests.json"
        bad.write_text(json.dumps({"policy": "missing-policy.json", "cases": []}), encoding="utf-8")
        self.assertEqual(self.cli("test", str(bad))[0], 2)
        self.assertEqual(self.cli("check", "--policy", str(self.tmp / "nope.json"), "x")[0], 2)
        (self.tmp / "broken.json").write_text("{not json", encoding="utf-8")
        self.assertEqual(self.cli("lint", str(self.tmp / "broken.json"))[0], 2)
        self.assertEqual(self.cli("check", "--no-such-flag")[0], 2)
        code, _, err = self.cli("approvals", "--queue", str(self.tmp / "q.json"), "approve", "nope", "--reviewer", "a")
        self.assertEqual(code, 2)
        self.assertIn("not found", err)

    def test_bad_test_file_and_empty_call_log_exit_2(self):
        (self.tmp / "list.json").write_text("[]", encoding="utf-8")
        (self.tmp / "broken.json").write_text("{not json", encoding="utf-8")
        for name in ("list.json", "broken.json"):
            code, _, err = self.cli("test", str(self.tmp / name))
            self.assertEqual(code, 2, err)
            self.assertIn(name, err)
        (self.tmp / "calls.jsonl").write_text("not json\n", encoding="utf-8")
        code, _, err = self.cli("simulate", "--policy", str(POLICY), str(self.tmp / "calls.jsonl"), "--fail-on", "deny")
        self.assertEqual(code, 2)  # never a vacuous pass
        self.assertIn("no tool calls", err)

    # 3
    def test_runtime_errors_exit_3(self):
        code, _, err = self.run_cmd("read_order", "no-such-program-plumbgate-test")
        self.assertEqual(code, 3)
        self.assertIn("command not found", err)
        with mock.patch.object(cli.Gate, "execute", side_effect=RuntimeError("boom")):
            code, _, err = self.run_cmd("read_order", sys.executable, "-c", "pass")
        self.assertEqual(code, 3)
        self.assertIn("internal error", err)
        self.assertNotIn("Traceback", err)
        with mock.patch.object(cli.Gate, "execute", side_effect=PermissionError("audit log is read-only")):
            self.assertEqual(self.run_cmd("read_order", sys.executable, "-c", "pass")[0], 3)
        proxy = subprocess.run(
            [sys.executable, "-m", "plumbgate", "mcp-proxy", "--policy", str(POLICY), "--queue", str(self.tmp / "q.json"),
             "--audit", str(self.tmp / "a.jsonl"), "--", str(self.tmp / "no-such-server")],
            input=b"", capture_output=True, cwd=str(POLICY.parents[2]), timeout=60)
        self.assertEqual(proxy.returncode, 3)
        self.assertIn(b"cannot start the MCP server", proxy.stderr)
        self.assertNotIn(b"Traceback", proxy.stderr)

    def test_busy_queue_exits_3(self):
        from plumbgate._lock import LockTimeout
        from plumbgate.approvals import ApprovalError
        busy = ApprovalError("approval queue is busy")
        busy.__cause__ = LockTimeout("timed out")
        with mock.patch.object(cli.ApprovalQueue, "list", side_effect=busy):
            self.assertEqual(self.cli("approvals", "--queue", str(self.tmp / "q.json"), "list")[0], 3)

    def test_traceback_only_with_debug(self):
        with mock.patch.object(cli.Gate, "execute", side_effect=RuntimeError("boom")):
            _, _, err = self.cli("--debug", "run", "--policy", str(POLICY), "--queue", str(self.tmp / "q.json"),
                                 "--audit", str(self.tmp / "a.jsonl"), "read_order", "--", sys.executable, "-c", "pass")
            self.assertIn("Traceback", err)
            with mock.patch.dict(os.environ, {"PLUMB_DEBUG": "1"}):
                _, _, err = self.run_cmd("read_order", sys.executable, "-c", "pass")
            self.assertIn("Traceback", err)

    def test_plumb_debug_is_on_for_any_value_but_empty_or_0(self):
        with mock.patch.object(cli.Gate, "execute", side_effect=RuntimeError("boom")):
            for value, shown in (("true", True), ("yes", True), ("0", False), ("", False)):
                with self.subTest(value=value), mock.patch.dict(os.environ, {"PLUMB_DEBUG": value}):
                    _, _, err = self.run_cmd("read_order", sys.executable, "-c", "pass")
                    self.assertEqual("Traceback" in err, shown)

    # 130
    def test_ctrl_c_exits_130(self):
        with mock.patch.object(cli.Gate, "execute", side_effect=KeyboardInterrupt):
            code, _, err = self.run_cmd("read_order", sys.executable, "-c", "pass")
        self.assertEqual(code, 130)
        self.assertNotIn("Traceback", err)

    # run passes the wrapped command's code through
    def test_run_passes_the_command_exit_code_through(self):
        self.assertEqual(self.run_cmd("read_order", sys.executable, "-c", "raise SystemExit(7)")[0], 7)
        self.assertEqual(self.run_cmd("read_order", sys.executable, "-c", "pass")[0], 0)


if __name__ == "__main__":
    unittest.main()
