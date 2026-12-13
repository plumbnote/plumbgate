"""A tiny stdio MCP server with three order tools (stubs: they only say they ran).

Started by `plumbgate mcp-proxy`, never by you directly. Newline-delimited JSON-RPC, stdlib only.
"""
import json
import sys

TOOLS = [
    {"name": "read_order", "description": "Read an order", "inputSchema": {"type": "object"}},
    {"name": "refund_order", "description": "Refund an order", "inputSchema": {"type": "object"}},
    {"name": "delete_order", "description": "Delete an order", "inputSchema": {"type": "object"}},
]

for line in sys.stdin:
    msg = json.loads(line)
    if "id" not in msg:
        continue  # notifications get no reply
    method = msg.get("method")
    if method == "initialize":
        result = {"protocolVersion": "2025-06-18", "capabilities": {"tools": {}},
                  "serverInfo": {"name": "orders", "version": "0.0.1"}}
    elif method == "tools/list":
        result = {"tools": TOOLS}
    elif method == "tools/call":
        params = msg["params"]
        text = f"orders server ran {params['name']} with {json.dumps(params.get('arguments', {}), sort_keys=True)}"
        result = {"content": [{"type": "text", "text": text}], "isError": False}
    else:
        result = {}
    sys.stdout.write(json.dumps({"jsonrpc": "2.0", "id": msg["id"], "result": result}) + "\n")
    sys.stdout.flush()
