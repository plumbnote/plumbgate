# MCP proxy

`plumbgate mcp-proxy` sits between an MCP client and a stdio MCP server and applies a policy to
every `tools/call`. This example starts the real proxy in front of `orders_server.py` (three stub
order tools) and plays the client:

- `read_order` is allowed and reaches the server;
- `refund_order` is held; a simulated reviewer approves it with `plumbgate approvals approve`, and
  the identical call then runs once;
- `delete_order` is denied and never reaches the server.

| File | |
|---|---|
| `policy.json` | The policy the proxy enforces |
| `orders_server.py` | A minimal stdio MCP server (stdlib only) |
| `client.py` | Starts the proxy, sends the calls, checks every answer |

## Run

```sh
python examples/mcp-proxy/client.py
```

Expected: five `[ok ]` lines, the path of the audit log, `example passed`, exit `0`.

In a real MCP client, the same setup is this server entry (paths shortened):

```json
{"mcpServers": {"orders": {"command": "plumbgate",
  "args": ["mcp-proxy", "--policy", "/path/policy.json", "--", "python", "/path/orders_server.py"]}}}
```
