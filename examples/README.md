# Examples

Each folder is a small, runnable example with its own README. Run the commands from the root of a
checkout of this repository after installing PlumbGate (`pip install plumbgate`, or `pip install -e .`
in the checkout). CI runs every command below on each pull request (`tests/test_examples.py`).

| Folder | What it shows |
|---|---|
| [support-refunds](support-refunds/) | A complete policy with decision tests and a tool-call log: lint, test, check, simulate |
| [agent-tool-loop](agent-tool-loop/) | The Python `Gate` inside an agent's tool dispatcher |
| [mcp-proxy](mcp-proxy/) | `plumbgate mcp-proxy` in front of a stdio MCP server: allow, hold, approve, deny |
| [policy-diff](policy-diff/) | What changes when you edit a policy, replayed against real calls |
| [ci-reports](ci-reports/) | JUnit, Markdown, HTML and JSON reports from policy tests, including a failing case |

The built-in templates in the desktop app (Ctrl+K, "Browse policy templates") and the MCP resources
`plumbgate://examples/{id}` are three more example policies with tests.
