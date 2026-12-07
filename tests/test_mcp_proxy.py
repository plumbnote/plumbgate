"""The MCP stdio proxy, run as a real subprocess in front of a real child server process."""
from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from plumbgate import ApprovalQueue, AuditLog

REPO = Path(__file__).resolve().parent.parent
SERVER = Path(__file__).with_name("_fake_mcp_server.py")
POLICY = {
    "name": "mcp",
    "default": "deny",
    "rules": [
        {"action": "read_order", "decision": "allow"},
        {"action": "refund_order", "decision": "request_approval",
         "params": {"order_id": {"type": "string"}, "amount": {"type": "number", "max": 500}}},
    ],
}


def call(id_, name, arguments):
    return {"jsonrpc": "2.0", "id": id_, "method": "tools/call", "params": {"name": name, "arguments": arguments}}


class TestMcpProxy(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.work = Path(self._tmp.name)
        (self.work / "policy.json").write_text(json.dumps(POLICY), encoding="utf-8")
        self.server_log = self.work / "server-calls.jsonl"

    def proxy(self, lines: list) -> dict:
        """Send lines through the proxy; return replies keyed by JSON-RPC id."""
        payload = "".join((line if isinstance(line, str) else json.dumps(line)) + "\n" for line in lines)
        result = subprocess.run(
            [sys.executable, "-m", "plumbgate", "mcp-proxy",
             "--policy", str(self.work / "policy.json"), "--queue", str(self.work / "queue.json"),
             "--audit", str(self.work / "audit.jsonl"), "--", sys.executable, str(SERVER), str(self.server_log)],
            input=payload.encode("utf-8"), capture_output=True, cwd=str(REPO), timeout=60,
        )
        self.assertEqual(result.returncode, 0, result.stderr.decode("utf-8", "replace"))
        return {reply.get("id"): reply for reply in map(json.loads, result.stdout.decode("utf-8").splitlines())}

    def server_calls(self) -> list:
        if not self.server_log.exists():
            return []
        return [json.loads(line) for line in self.server_log.read_text(encoding="utf-8").splitlines()]

    def test_allow_deny_and_passthrough(self):
        replies = self.proxy([
            {"jsonrpc": "2.0", "id": 1, "method": "tools/list"},
            call(2, "read_order", {"order_id": "A-1001"}),
            call(3, "delete_order", {"order_id": "A-1001"}),
            call(4, "refund_order", {"order_id": "A-1001", "amount": 9999}),
            {"jsonrpc": "2.0", "method": "tools/call", "params": {"name": "delete_order", "arguments": {}}},
        ])
        self.assertEqual(len(replies[1]["result"]["tools"]), 3)
        self.assertEqual(replies[2]["result"]["content"][0]["text"], "server ran read_order")
        self.assertTrue(replies[3]["result"]["isError"])
        self.assertIn("default deny", replies[3]["result"]["content"][0]["text"])
        self.assertIn("above the maximum", replies[4]["result"]["content"][0]["text"])
        self.assertEqual(self.server_calls(), [{"arguments": {"order_id": "A-1001"}, "name": "read_order"}])

    def test_approval_flow_runs_the_call_exactly_once(self):
        refund = call(1, "refund_order", {"order_id": "A-1001", "amount": 40})
        held = self.proxy([refund])[1]["result"]
        self.assertTrue(held["isError"])
        self.assertIn("held for human approval", held["content"][0]["text"])
        self.assertIn("still waiting", self.proxy([refund])[1]["result"]["content"][0]["text"])
        self.assertEqual(self.server_calls(), [])

        queue = ApprovalQueue(self.work / "queue.json")
        (pending,) = queue.list()  # the retry did not create a second request
        queue.approve(pending.id, "alice")

        tampered = call(2, "refund_order", {"order_id": "A-1001", "amount": 400})
        replies = self.proxy([tampered, refund, dict(refund, id=3)])
        self.assertIn("held for human approval", replies[2]["result"]["content"][0]["text"])  # a new request
        self.assertEqual(replies[1]["result"]["content"][0]["text"], "server ran refund_order")
        self.assertTrue(replies[3]["result"]["isError"])  # the replay needs its own approval
        self.assertEqual(self.server_calls(), [{"arguments": {"amount": 40, "order_id": "A-1001"}, "name": "refund_order"}])
        self.assertEqual(queue.get(pending.id).status, "consumed")
        self.assertTrue(AuditLog(self.work / "audit.jsonl").verify().ok)

    def test_ambiguous_or_malformed_messages_are_never_forwarded(self):
        replies = self.proxy([
            '{"jsonrpc":"2.0","id":1,"method":"ping","method":"tools/call","params":{"name":"delete_order"}}',
            json.dumps([call(2, "delete_order", {})]),
            "this is not json",
            call(5, "read_order", None),
            call(6, None, {}),
            {"jsonrpc": "2.0", "id": 7, "method": "tools/call"},
        ])
        self.assertIn("rejected", replies[None]["error"]["message"])
        for id_ in (5, 6, 7):
            self.assertTrue(replies[id_]["result"]["isError"])
        self.assertEqual(self.server_calls(), [])


if __name__ == "__main__":
    unittest.main()
