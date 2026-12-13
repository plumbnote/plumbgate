# PlumbGate plugin

Bundles PlumbGate's read-only MCP server (`uvx plumbgate mcp`) and the PlumbGate skill.

Claude Code:

```text
/plugin marketplace add plumbnote/plumbgate
/plugin install plumbgate@plumbgate
```

Needs [uv](https://docs.astral.sh/uv/) for `uvx`. `plugin.json` and `mcp.json` in this folder
describe the same server for other agent hosts that read the agent-plugins format.
`skills/plumbgate/SKILL.md` is a copy of `plumbgate/skill/SKILL.md` (a test keeps them identical).
See [docs/CONNECT_YOUR_AGENT.md](../../docs/CONNECT_YOUR_AGENT.md).
