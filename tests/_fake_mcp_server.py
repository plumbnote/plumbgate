"""Minimal stdio MCP-style server for the proxy tests (not a test module).

Speaks newline-delimited JSON-RPC. Appends every tools/call it actually receives to the
file named in argv[1], and the method of every other message to argv[1] + ".methods", so
tests can prove which calls reached the server.
"""
import json
import sys

log_path = sys.argv[1]
for raw in sys.stdin:
    msg = json.loads(raw)
    method = msg.get("method")
    if method != "tools/call":
        with open(log_path + ".methods", "a", encoding="utf-8") as f:
            f.write(json.dumps({"method": method, "params": msg.get("params")}, sort_keys=True) + "\n")
    if method == "tools/call":
        with open(log_path, "a", encoding="utf-8") as f:
            f.write(json.dumps(msg["params"], sort_keys=True) + "\n")
        result = {"content": [{"type": "text", "text": "server ran " + msg["params"]["name"]}], "isError": False}
    elif method == "tools/list":
        result = {"tools": [{"name": "read_order"}, {"name": "refund_order"}, {"name": "delete_order"}]}
    else:
        result = {}
    if "id" in msg:
        sys.stdout.write(json.dumps({"jsonrpc": "2.0", "id": msg["id"], "result": result}) + "\n")
        sys.stdout.flush()
