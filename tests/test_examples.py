"""Run every example exactly as its README documents it, and check the documented exit code."""
import shlex
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

# (example folder, command as written in its README, expected exit code, text the output must contain)
EXAMPLES = [
    ("support-refunds", "plumbgate lint examples/support-refunds/support-refunds.json", 0, "no warnings"),
    ("support-refunds", "plumbgate test examples/support-refunds/support-refunds.tests.json", 0, "7/7 passed"),
    ("support-refunds", "plumbgate check --policy examples/support-refunds/support-refunds.json refund_order "
                        "--param order_id=A-1001 --param-json amount=40 --explain", 4, "request_approval"),
    ("support-refunds", "plumbgate simulate --policy examples/support-refunds/support-refunds.json "
                        "examples/support-refunds/calls.jsonl", 0, "TOTAL"),
    ("agent-tool-loop", "python examples/agent-tool-loop/agent_tool_loop.py", 0, "email sent"),
    ("mcp-proxy", "python examples/mcp-proxy/client.py", 0, "example passed"),
    ("policy-diff", "plumbgate diff examples/policy-diff/old.json examples/policy-diff/new.json "
                    "--calls examples/policy-diff/calls.jsonl", 1, "2 call(s) change decision"),
    ("ci-reports", "plumbgate test examples/support-refunds/support-refunds.tests.json "
                   "examples/ci-reports/failing.tests.json --format junit --format md --format html --format json "
                   "--out examples/ci-reports/out", 1, "8/9 passed"),
]


class ExamplesTest(unittest.TestCase):
    def test_each_example_runs_as_documented(self):
        for folder, command, code, text in EXAMPLES:
            with self.subTest(command=command):
                readme = (ROOT / "examples" / folder / "README.md").read_text(encoding="utf-8")
                self.assertIn(command, readme.replace("\n", " "), "the README must show this exact command")
                argv = shlex.split(command)
                argv = [sys.executable, "-m", "plumbgate", *argv[1:]] if argv[0] == "plumbgate" else [sys.executable, *argv[1:]]
                with tempfile.TemporaryDirectory() as home:
                    proc = subprocess.run(argv, cwd=ROOT, capture_output=True, text=True, timeout=120,
                                          env={**__import__("os").environ, "PLUMBGATE_HOME": home})
                self.assertEqual(proc.returncode, code, proc.stdout + proc.stderr)
                self.assertIn(text, proc.stdout)
        out = ROOT / "examples" / "ci-reports" / "out"
        self.assertEqual(sorted(p.name for p in out.iterdir()), ["junit.xml", "report.html", "report.json", "report.md"])
        shutil.rmtree(out)

    def test_every_example_folder_has_a_readme_with_a_run_section(self):
        folders = [p for p in (ROOT / "examples").iterdir() if p.is_dir()]
        self.assertEqual({p.name for p in folders}, {f for f, *_ in EXAMPLES})
        for folder in folders:
            self.assertIn("## Run", (folder / "README.md").read_text(encoding="utf-8"), folder.name)


if __name__ == "__main__":
    unittest.main()
