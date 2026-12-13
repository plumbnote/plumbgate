"""`plumbgate mcp` (stdio server), `plumbgate mcp setup` and `plumbgate skill`."""
from __future__ import annotations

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

from plumbgate import ApprovalQueue, AuditLog, mcp_setup
from plumbgate.cli import main
from plumbgate.mcp_server import TOOLS

REPO = Path(__file__).resolve().parent.parent
POLICY = REPO / "examples" / "support-refunds" / "support-refunds.json"


def call(id_, name, arguments):
    return {"jsonrpc": "2.0", "id": id_, "method": "tools/call", "params": {"name": name, "arguments": arguments}}


class TestMcpServer(unittest.TestCase):
    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name)

    def serve(self, lines: list) -> dict:
        """Round-trip through a real `python -m plumbgate mcp` process; replies keyed by id."""
        data = "".join((x if isinstance(x, str) else json.dumps(x)) + "\n" for x in lines)
        env = {**os.environ, "PLUMBGATE_HOME": str(self.home)}
        proc = subprocess.run([sys.executable, "-m", "plumbgate", "mcp"], input=data.encode(), capture_output=True,
                              cwd=REPO, env=env, timeout=60)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        replies = [json.loads(line) for line in proc.stdout.decode().splitlines()]  # stdout is only JSON-RPC
        return {r["id"]: r for r in replies}

    def test_round_trip(self) -> None:
        queue = ApprovalQueue(self.home / "queue.json")
        held = queue.submit("refund_order", {"amount": 40}, policy_name="p", reason="refunds need a human")
        AuditLog(self.home / "audit.jsonl").record("decision", action="read_order", decision="allow")
        replies = self.serve([
            {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {"protocolVersion": "2025-03-26"}},
            {"jsonrpc": "2.0", "method": "notifications/initialized"},
            {"jsonrpc": "2.0", "id": 2, "method": "tools/list"},
            call(3, "check_call", {"policy": str(POLICY), "action": "refund_order",
                                   "params": {"order_id": "A-1001", "amount": 40}}),
            call(4, "check_call", {"policy": str(POLICY / "missing.json"), "action": "x"}),
            "{not json",
            {"jsonrpc": "2.0", "id": 5, "method": "completion/complete"},
            call(6, "list_pending_approvals", {}),
            call(7, "verify_audit", {}),
            call(8, "check_call", {"policy": str(POLICY), "action": "x", "extra": 1}),
            {"jsonrpc": "2.0", "id": 9, "method": "ping"},
            {"jsonrpc": "2.0", "id": 10, "method": "initialize", "params": {"protocolVersion": "1999-01-01"}},
        ])
        self.assertEqual(replies[1]["result"]["protocolVersion"], "2025-03-26")
        self.assertEqual(replies[1]["result"]["capabilities"], {"tools": {}, "resources": {}, "prompts": {}})
        self.assertEqual(replies[1]["result"]["serverInfo"]["name"], "plumbgate")
        tools = {t["name"]: t for t in replies[2]["result"]["tools"]}
        self.assertEqual(set(tools), {"check_call", "list_pending_approvals", "verify_audit", "get_reference"})
        for tool in tools.values():
            self.assertIs(tool["inputSchema"]["additionalProperties"], False)
            self.assertIn("required", tool["inputSchema"])
        ok = replies[3]["result"]
        self.assertFalse(ok["isError"])
        self.assertIn("decision: request_approval", ok["content"][0]["text"])
        self.assertIn("rule 1: selected", ok["content"][0]["text"])
        self.assertTrue(replies[4]["result"]["isError"])
        self.assertIn("policy file not found", replies[4]["result"]["content"][0]["text"])
        self.assertEqual(replies[None]["error"]["code"], -32700)
        self.assertEqual(replies[5]["error"]["code"], -32601)
        self.assertIn(held.id, replies[6]["result"]["content"][0]["text"])
        self.assertIn("hash chain intact", replies[7]["result"]["content"][0]["text"])
        self.assertIn("unknown argument 'extra'", replies[8]["result"]["content"][0]["text"])
        self.assertEqual(replies[9]["result"], {})
        self.assertEqual(replies[10]["result"]["protocolVersion"], "2025-06-18")
        self.assertEqual(queue.list("pending")[0].id, held.id)  # read-only: still pending

    def test_no_tool_can_approve(self) -> None:
        for name in TOOLS:
            self.assertNotRegex(name, "approve|reject|cancel|consume")


class TestSetup(unittest.TestCase):
    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name)
        patcher = mock.patch.dict(os.environ, {"HOME": tmp.name, "USERPROFILE": tmp.name,
                                               "APPDATA": str(self.home / "AppData")})
        patcher.start()
        self.addCleanup(patcher.stop)

    def cli(self, *argv: str) -> tuple[int, str, str]:
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = main(list(argv))
        return code, out.getvalue(), err.getvalue()

    def test_fresh_file_then_idempotent(self) -> None:
        for client in ("claude-desktop", "cursor", "gemini"):
            path = mcp_setup.config_path(client)
            self.assertTrue(str(path).startswith(str(self.home)))
            code, out, _ = self.cli("mcp", "setup", "--client", client)
            self.assertEqual(code, 0)
            self.assertIn("Restart", out)
            first = path.read_bytes()
            self.assertEqual(json.loads(first)["mcpServers"]["plumbgate"],
                             {"command": sys.executable, "args": ["-m", "plumbgate", "mcp"]})
            self.assertEqual(self.cli("mcp", "setup", "--client", client)[0], 0)
            self.assertEqual(path.read_bytes(), first)

    def test_merge_keeps_other_servers_and_backs_up(self) -> None:
        path = mcp_setup.config_path("gemini")
        path.parent.mkdir(parents=True)
        original = {"theme": "dark", "mcpServers": {"other": {"command": "x"}}}
        path.write_text(json.dumps(original), encoding="utf-8")
        self.assertEqual(self.cli("mcp", "setup", "--client", "gemini")[0], 0)
        data = json.loads(path.read_text(encoding="utf-8"))
        self.assertEqual(data["theme"], "dark")
        self.assertEqual(set(data["mcpServers"]), {"other", "plumbgate"})
        self.assertEqual(json.loads(path.with_name("settings.json.bak").read_text(encoding="utf-8")), original)

    def test_invalid_json_refused(self) -> None:
        path = mcp_setup.config_path("cursor")
        path.parent.mkdir(parents=True)
        for text in ("{broken", '{"mcpServers": []}'):
            path.write_text(text, encoding="utf-8")
            code, _, err = self.cli("mcp", "setup", "--client", "cursor")
            self.assertEqual(code, 2)
            self.assertTrue(err.startswith("error: ") and "Nothing was changed" in err, err)
            self.assertEqual(path.read_text(encoding="utf-8"), text)

    def test_print_clients_write_nothing(self) -> None:
        for client in ("claude-code", "codex", "opencode", "vscode"):
            code, out, _ = self.cli("mcp", "setup", "--client", client)
            self.assertEqual(code, 0)
            self.assertIn("plumbgate", out)
        self.assertIn("claude mcp add --scope user plumbgate -- ", self.cli("mcp", "setup", "--client", "claude-code")[1])
        self.assertIn("codex mcp add plumbgate -- ", self.cli("mcp", "setup", "--client", "codex")[1])
        self.assertIn("opencode mcp add plumbgate -- ", self.cli("mcp", "setup", "--client", "opencode")[1])
        self.assertIn('"type": "stdio"', self.cli("mcp", "setup", "--client", "vscode")[1])
        self.assertEqual(self.cli("mcp", "setup", "--client", "cursor", "--print")[0], 0)
        code, out, _ = self.cli("mcp", "setup")
        self.assertEqual(code, 0)
        for client in mcp_setup.CLIENTS:
            self.assertIn(client, out)
        self.assertIn("mcp-proxy", out)
        self.assertEqual(list(self.home.iterdir()), [])

    def test_skill(self) -> None:
        text = mcp_setup.SKILL.read_text(encoding="utf-8")
        self.assertTrue(text.startswith("---\n"))
        front, body = text[4:].split("\n---\n", 1)
        fields = dict(line.split(": ", 1) for line in front.splitlines())
        self.assertEqual(fields["name"], "plumbgate")
        self.assertGreater(len(fields["description"]), 40)
        self.assertLessEqual(len(body.strip().splitlines()), 80)
        self.assertEqual(self.cli("skill", "path")[1].strip(), str(mcp_setup.SKILL))
        self.assertEqual(self.cli("skill", "install")[0], 0)
        target = self.home / ".claude" / "skills" / "plumbgate" / "SKILL.md"
        self.assertEqual(target.read_text(encoding="utf-8"), text)
        target.write_text("old", encoding="utf-8")
        self.assertEqual(self.cli("skill", "install")[0], 0)
        self.assertEqual(target.with_name("SKILL.md.bak").read_text(encoding="utf-8"), "old")


if __name__ == "__main__":
    unittest.main()
