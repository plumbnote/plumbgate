# Agent tool loop

The integration pattern for any agent framework: every tool call the model emits goes through one
`dispatch()` function, which calls `gate.execute(tool, name, arguments, approval_id=...)`. Holds and
denials come back to the model as plain tool-result text, so the model can never change a decision.

The model is simulated by a fixed list of tool calls and the tools are stubs, so it runs offline.
The queue and audit log go to a temporary folder.

## Run

```sh
python examples/agent-tool-loop/agent_tool_loop.py
```

Expected: `search_docs` runs; `send_email` is held, and a retry before review is still held; an
unknown tool is denied; after a simulated reviewer approves, the identical `send_email` runs once; a
third send needs a new approval. Exit `0`.
