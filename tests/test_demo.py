"""Tests for demo output compatibility."""
from __future__ import annotations

import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from plumbgate.policy import Policy


class TestDemo(unittest.TestCase):
    """Test that demo output remains byte-identical."""

    def test_demo_output_exact(self):
        """Run demo/run.py and verify exact output."""
        repo_root = Path(__file__).parent.parent
        demo_script = repo_root / "demo" / "run.py"
        result = subprocess.run(
            [sys.executable, str(demo_script)],
            capture_output=True,
            text=True,
        )
        self.assertEqual(result.returncode, 0)
        expected = "read_order       allow\nrefund_order     request approval\ndelete_order     deny\n"
        self.assertEqual(result.stdout, expected)
        self.assertEqual(result.stderr, "")

    def test_policy_produces_same_decisions(self):
        """Verify the policy file produces same decisions as demo fixture."""
        repo_root = Path(__file__).parent.parent
        fixture_path = repo_root / "demo" / "fixture.json"
        import json
        fixture = json.loads(fixture_path.read_text())

        policy = Policy.from_dict({
            "name": "demo",
            "default": "deny",
            "rules": [
                {"action": "read_order", "decision": "allow"},
                {"action": "refund_order", "decision": "request approval"},  # Legacy spelling
            ],
        })

        for action in fixture["actions"]:
            decision = policy.evaluate(action)
            expected = fixture["policy"].get(action, "deny")
            # Normalize legacy
            if expected == "request approval":
                expected = "request_approval"
            self.assertEqual(decision.decision, expected, f"Action {action}: expected {expected}, got {decision.decision}")


if __name__ == "__main__":
    unittest.main()