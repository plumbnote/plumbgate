"""Exit codes follow the table shared by the Plumb apps: 1 = a check found something, 2 = could not do it."""

import contextlib
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from plumbgate import cli  # noqa: E402
from plumbgate.cli import main  # noqa: E402


class ExitCodeTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.tmp = Path(self._tmp.name)

    def tearDown(self):
        self._tmp.cleanup()

    def test_a_bad_test_file_exits_2_not_1(self):
        bad = self.tmp / "tests.json"
        bad.write_text(json.dumps({"policy": "missing-policy.json", "cases": []}), encoding="utf-8")
        err = io.StringIO()
        with contextlib.redirect_stderr(err), contextlib.redirect_stdout(io.StringIO()):
            code = main(["test", str(bad)])
        self.assertEqual(code, 2)
        self.assertIn("error", err.getvalue().lower())

    def test_run_exits_2_when_the_gate_itself_fails(self):
        policy = Path(__file__).resolve().parents[1] / "policies" / "support-refunds.json"
        argv = ["run", "--policy", str(policy), "--queue", str(self.tmp / "q.json"), "--audit", str(self.tmp / "a.jsonl"),
                "read_order", "--", sys.executable, "-c", "pass"]
        err = io.StringIO()
        with mock.patch.object(cli.Gate, "execute", side_effect=RuntimeError("queue is locked")), \
                contextlib.redirect_stderr(err), contextlib.redirect_stdout(io.StringIO()):
            code = main(argv)
        self.assertEqual(code, 2)
        self.assertIn("queue is locked", err.getvalue())


if __name__ == "__main__":
    unittest.main()
