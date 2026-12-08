"""The end-to-end demo runs the real engine and checks itself.

Replaces the pre-1.2 tests that pinned the old demo's three lines of output; that demo was a
dictionary lookup that never touched the policy engine.
"""
from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from plumbgate import ApprovalQueue, AuditLog

REPO = Path(__file__).resolve().parent.parent


class TestDemo(unittest.TestCase):
    def run_demo(self, argv):
        return subprocess.run([sys.executable] + argv, capture_output=True, text=True, cwd=str(REPO), timeout=120)

    def test_demo_script_end_to_end(self):
        with tempfile.TemporaryDirectory() as tmp:
            result = self.run_demo([str(REPO / "demo" / "run.py"), tmp])
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            out = result.stdout
            self.assertNotIn("BUG", out)
            self.assertIn("SIMULATED", out)
            self.assertIn("Demo passed: 1 allowed, 1 approved and executed exactly once, 7 blocked.", out)
            out.encode("ascii")  # safe on any Windows console code page

            # The artefacts the demo leaves behind agree with what it printed.
            audit = AuditLog(Path(tmp) / "audit.jsonl")
            self.assertTrue(audit.verify().ok)
            executed = [e["action"] for e in audit.query(events="executed", newest_first=False)]
            self.assertEqual(executed, ["read_order", "refund_order"])
            self.assertEqual(len(audit.query(events="blocked")), 7)
            (request,) = ApprovalQueue(Path(tmp) / "queue.json").list()
            self.assertEqual(request.status, "consumed")
            self.assertEqual(request.params, {"order_id": "A-1001", "amount": 40})
            self.assertEqual(json.loads((Path(tmp) / "policies" / "support-desk-demo.json").read_text(encoding="utf-8"))["default"], "deny")

    def test_integration_example_runs(self):
        result = self.run_demo([str(REPO / "examples" / "agent_tool_loop.py")])
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("(stub) email sent to customer@example.com", result.stdout)

    def test_demo_subcommand(self):
        result = self.run_demo(["-m", "plumbgate", "demo"])
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("Demo passed", result.stdout)


if __name__ == "__main__":
    unittest.main()
