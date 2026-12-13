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
        {"action": "transfer", "decision": "allow", "params": {"to": {"type": "string"}}},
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

    def test_methods_other_than_tools_call_are_default_deny(self):
        # PG-03: resources/read, prompts/get, completion/complete ... are gated by method name.
        policy = dict(POLICY, rules=POLICY["rules"] + [
            {"action": "prompts/get", "decision": "allow", "match": {"name": "greeting"}}])
        (self.work / "policy.json").write_text(json.dumps(policy), encoding="utf-8")
        replies = self.proxy([
            {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {"protocolVersion": "2025-06-18"}},
            {"jsonrpc": "2.0", "method": "notifications/initialized"},
            {"jsonrpc": "2.0", "id": 2, "method": "ping"},
            {"jsonrpc": "2.0", "id": 3, "method": "resources/list"},
            {"jsonrpc": "2.0", "id": 4, "method": "resources/read", "params": {"uri": "file:///etc/passwd"}},
            {"jsonrpc": "2.0", "id": 5, "method": "prompts/get", "params": {"name": "secret"}},
            {"jsonrpc": "2.0", "id": 6, "method": "prompts/get", "params": {"name": "greeting"}},
            {"jsonrpc": "2.0", "id": 7, "method": "completion/complete", "params": {"ref": {}}},
            {"jsonrpc": "2.0", "id": 8, "method": "some/new-method"},
            {"jsonrpc": "2.0", "id": 99, "result": {"roots": []}},  # reply to a server request
        ])
        for id_ in (1, 2, 3, 6):
            self.assertEqual(replies[id_]["result"], {}, id_)
        for id_ in (4, 5, 7, 8):
            self.assertIn("default deny", replies[id_]["error"]["message"], id_)
        log = Path(str(self.server_log) + ".methods")
        seen = [json.loads(line)["method"] for line in log.read_text(encoding="utf-8").splitlines()]
        self.assertEqual(seen, ["initialize", "notifications/initialized", "ping", "resources/list", "prompts/get", None])
        self.assertEqual(self.server_calls(), [])

    def test_requests_shaped_as_notifications_are_not_gated_or_queued(self):
        # A "notifications/..." method with an id is a request: gated like any other (default deny).
        # A gated method without an id (a notification-form tools/call) gets no reply, so it is
        # dropped: never forwarded and never queued for a reviewer.
        replies = self.proxy([
            {"jsonrpc": "2.0", "id": 1, "method": "notifications/initialized"},
            {"jsonrpc": "2.0", "method": "tools/call", "params": {"name": "refund_order",
                                                                    "arguments": {"order_id": "A-1", "amount": 1}}},
            {"jsonrpc": "2.0", "method": "tools/call", "params": {"name": "read_order", "arguments": {}}},
            {"jsonrpc": "2.0", "method": "resources/read", "params": {"uri": "file:///etc/passwd"}},
        ])
        self.assertIn("default deny", replies[1]["error"]["message"])
        self.assertEqual(list(replies), [1])
        self.assertFalse(Path(str(self.server_log) + ".methods").exists())
        self.assertEqual(self.server_calls(), [])
        self.assertEqual(ApprovalQueue(self.work / "queue.json").list(), [])

    def test_malformed_queue_entry_does_not_crash_the_proxy(self):
        # PG-04: a schema-invalid entry used to kill the proxy with a TypeError.
        (self.work / "queue.json").write_text('{"requests":[{"id":"x"}, 7]}', encoding="utf-8")
        replies = self.proxy([
            call(1, "read_order", {"order_id": "A-1001"}),
            call(2, "refund_order", {"order_id": "A-1001", "amount": 40}),
        ])
        self.assertEqual(replies[1]["result"]["content"][0]["text"], "server ran read_order")
        self.assertIn("held for human approval", replies[2]["result"]["content"][0]["text"])
        data = json.loads((self.work / "queue.json").read_text(encoding="utf-8"))
        self.assertIn({"id": "x"}, data["requests"])  # kept untouched, never dropped
        self.assertIn(7, data["requests"])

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

    def test_deeply_nested_messages_are_refused_and_the_proxy_keeps_running(self):
        # Used to raise RecursionError out of the read loop: the proxy (and the server) died.
        def nested(n):
            return "[" * n + "]" * n
        replies = self.proxy([
            '{"jsonrpc":"2.0","id":1,"method":"tools/call","params":{"name":"read_order","arguments":{"x":'
            + nested(100000) + "}}}",
            '{"jsonrpc":"2.0","id":2,"method":"tools/call","params":{"name":"refund_order","arguments":{"x":'
            + nested(950) + "}}}",
            call(4, "read_order", {"order_id": "A-1"}),
        ])
        self.assertIn("rejected", replies[None]["error"]["message"])
        self.assertIn("nested deeper", replies[2]["result"]["content"][0]["text"])
        self.assertEqual(replies[4]["result"]["content"][0]["text"], "server ran read_order")
        self.assertEqual(self.server_calls(), [{"arguments": {"order_id": "A-1"}, "name": "read_order"}])
        self.assertEqual(ApprovalQueue(self.work / "queue.json").list(), [])

    def test_approval_id_argument_is_never_forwarded_unevaluated(self):
        replies = self.proxy([
            call(1, "transfer", {"to": "acct-1", "approval_id": "x; DROP TABLE"}),
            call(2, "transfer", {"to": "acct-1", "extra": "x"}),
            call(3, "transfer", {"to": "acct-1"}),
        ])
        self.assertTrue(replies[1]["result"]["isError"])
        self.assertIn("approval_id", replies[1]["result"]["content"][0]["text"])
        self.assertTrue(replies[2]["result"]["isError"])
        self.assertEqual(self.server_calls(), [{"arguments": {"to": "acct-1"}, "name": "transfer"}])
        blocked = AuditLog(self.work / "audit.jsonl").query(events="blocked", newest_first=False)
        self.assertIn("approval_id", blocked[0]["reason"])

    def test_forwarded_arguments_are_exactly_the_evaluated_params(self):
        from plumbgate import Gate, Policy
        from plumbgate.mcp_proxy import handle_line

        gate = Gate(Policy.from_dict(POLICY), ApprovalQueue(self.work / "queue.json"), AuditLog(self.work / "audit.jsonl"))
        seen = {}
        real_execute = gate.execute

        def spy(tool, action, params, approval_id=None):
            def recording_tool(**evaluated):
                seen["evaluated"] = evaluated
                return tool(**evaluated)
            return real_execute(recording_tool, action, params, approval_id=approval_id)

        gate.execute = spy
        sent = []
        self.assertIsNone(handle_line(gate, json.dumps(call(1, "read_order", {"order_id": "A-1"})).encode(), sent.append))
        self.assertEqual(json.loads(sent[0])["params"]["arguments"], seen["evaluated"])

    def test_queue_or_audit_failure_gets_a_tool_error_and_the_proxy_keeps_running(self):
        (self.work / "queue.json").write_text('{"requests": [', encoding="utf-8")  # corrupt
        replies = self.proxy([
            call(1, "refund_order", {"order_id": "A-1001", "amount": 40}),
            call(2, "read_order", {"order_id": "A-1001"}),
        ])
        text = replies[1]["result"]["content"][0]["text"]
        self.assertTrue(replies[1]["result"]["isError"])
        self.assertTrue(text.startswith("PlumbGate: ") and text.endswith("Not executed."), text)
        self.assertIn("corrupt", text)
        self.assertEqual(replies[2]["result"]["content"][0]["text"], "server ran read_order")

    def test_unwritable_audit_log_gets_a_tool_error_per_call(self):
        from plumbgate import Gate, Policy
        from plumbgate.mcp_proxy import handle_line

        blocked = self.work / "audit-dir"
        blocked.mkdir()
        gate = Gate(Policy.from_dict(POLICY), ApprovalQueue(self.work / "queue.json"), AuditLog(blocked))
        sent = []
        for id_ in (1, 2):
            reply = handle_line(gate, json.dumps(call(id_, "read_order", {"order_id": "A-1"})).encode(), sent.append)
            self.assertEqual(reply["id"], id_)
            self.assertTrue(reply["result"]["isError"])
            self.assertTrue(reply["result"]["content"][0]["text"].endswith("Not executed."))
        self.assertEqual(sent, [])

    def test_server_that_ignores_eof_does_not_hang_the_proxy(self):
        # PG-29
        import io
        import time
        from plumbgate import Gate, Policy
        from plumbgate.mcp_proxy import run_proxy

        gate = Gate(Policy.from_dict(POLICY), ApprovalQueue(self.work / "queue.json"), AuditLog(self.work / "audit.jsonl"))
        started = time.monotonic()
        run_proxy(gate, [sys.executable, "-c", "import time; time.sleep(120)"], io.BytesIO(b""), io.BytesIO())
        self.assertLess(time.monotonic() - started, 30)


    def test_meta_on_gated_methods_is_forwarded_but_not_fingerprinted(self):
        # Clients put per-request _meta (progressToken) in params: a retry carries a new one.
        from plumbgate import Gate
        from plumbgate.mcp_proxy import handle_line
        from plumbgate.policy import Policy

        policy = Policy.from_dict({"name": "m", "default": "deny", "rules": [
            {"action": "resources/read", "decision": "request_approval", "params": {"uri": {"type": "string"}}}]})
        queue = ApprovalQueue(self.work / "queue.json")
        gate = Gate(policy, queue, AuditLog(self.work / "audit.jsonl"))
        sent = []

        def read(id_, token):
            msg = {"jsonrpc": "2.0", "id": id_, "method": "resources/read",
                   "params": {"uri": "file:///a", "_meta": {"progressToken": token}}}
            return handle_line(gate, json.dumps(msg).encode(), sent.append)

        self.assertIn("held for human approval", read(1, 1)["error"]["message"])
        (pending,) = queue.list()
        self.assertEqual(pending.params, {"uri": "file:///a"})
        queue.approve(pending.id, "alice")
        self.assertIsNone(read(2, 2))
        self.assertEqual(json.loads(sent[0])["params"], {"uri": "file:///a", "_meta": {"progressToken": 2}})


if __name__ == "__main__":
    unittest.main()
