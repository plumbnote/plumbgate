---
title: Connect your agent
---

# Connect your agent

There are two different MCP connections, and most people want both:

| | What the agent gets | Command |
|---|---|---|
| **PlumbGate's own MCP server** | Read-only help: what a policy decides for a call, the approval queue, the audit log check, the policy schema, guides and examples | `plumbgate mcp` |
| **The MCP proxy** | Enforcement: every `tools/call` to *another* MCP server is allowed, denied or held by your policy | `plumbgate mcp-proxy --policy P -- SERVER_COMMAND` |

PlumbGate's own server has no tool that approves, rejects or cancels a request: an agent can never
approve its own held call.

## One command per client

```sh
plumbgate mcp setup --client claude-desktop
```

| Client | Command | What it does |
|---|---|---|
| Claude Desktop | `plumbgate mcp setup --client claude-desktop` | Adds the server to `claude_desktop_config.json` |
| Cursor | `plumbgate mcp setup --client cursor` | Adds it to `~/.cursor/mcp.json` |
| Gemini CLI | `plumbgate mcp setup --client gemini` | Adds it to `~/.gemini/settings.json` |
| VS Code | `plumbgate mcp setup --client vscode` | Prints the `.vscode/mcp.json` snippet |
| Claude Code | `plumbgate mcp setup --client claude-code` | Prints the `claude mcp add` command to run |
| Codex CLI | `plumbgate mcp setup --client codex` | Prints the `codex mcp add` command to run |
| OpenCode | `plumbgate mcp setup --client opencode` | Prints the `opencode mcp add` command to run |

`plumbgate mcp setup` with no `--client` lists all of them and changes nothing; `--print` shows the
JSON without writing it. A config file that already exists keeps its other servers and gets a `.bak`
copy first. Restart the client afterwards.

## Claude Code plugin

The plugin bundles the MCP server and the PlumbGate skill. In Claude Code:

```text
/plugin marketplace add plumbnote/plumbgate
/plugin install plumbgate@plumbgate
```

It starts the server with `uvx plumbgate mcp`, so it needs [uv](https://docs.astral.sh/uv/); nothing
else to install. Without uv, install PlumbGate with pip and use `plumbgate mcp setup --client
claude-code` instead. The skill alone: `plumbgate skill install` copies it to
`~/.claude/skills/plumbgate/`.

## What the agent can use

Tools (all read-only):

- `check_call`: the decision for one exact call (allow, deny or held) and the rule that decided.
- `list_pending_approvals`: calls waiting for a human.
- `verify_audit`: checks the audit log's hash chain.
- `get_reference`: the policy schema, the guides, the skill or an example policy, for clients that
  only support tools.

Resources: `plumbgate://schema/policy`, `plumbgate://docs/writing-policies`,
`plumbgate://docs/approvals`, `plumbgate://docs/skill`, and `plumbgate://examples/{id}` for the
built-in example policies (`support-refunds`, `infra-guardrails`, `data-export`).

Prompts: `write_policy` (describe your agent, get a policy with tests), `review_pending_approvals`
(a plain-language summary of the queue, without approving anything) and `explain_decision` (why a
policy decides what it does for one call).

The server also sends instructions on connect, so the agent knows the workflow without a prompt.

## Gate another MCP server

Replace the server's command in your client config with the proxy followed by the original command:

```json
{
  "mcpServers": {
    "orders": {
      "command": "plumbgate",
      "args": ["mcp-proxy", "--policy", "/path/policy.json", "--", "python", "/path/orders_mcp_server.py"]
    }
  }
}
```

The runnable version is [examples/mcp-proxy](https://github.com/plumbnote/plumbgate/tree/main/examples/mcp-proxy).
Held calls appear in the desktop app's Approval Queue; after approval the client sends the identical
call again and it is forwarded once.

## From the MCP Registry

PlumbGate is described for the [MCP Registry](https://registry.modelcontextprotocol.io) as
`io.github.plumbnote/plumbgate` (PyPI package `plumbgate`, started as `plumbgate mcp`). Clients
that install from the registry run the same server as above.

## Python and command-line agents

- Python: wrap tools with `Gate` (see [examples/agent-tool-loop](https://github.com/plumbnote/plumbgate/tree/main/examples/agent-tool-loop)).
- Any language: `plumbgate run --policy P ACTION --param k=v -- COMMAND`.
