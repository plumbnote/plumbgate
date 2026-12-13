---
layout: page
title: PlumbGate
permalink: /
---

PlumbGate decides, **before** an AI agent's tool call runs, whether it is allowed, denied or held
for a human to approve that exact call, and keeps a tamper-evident log of every decision. Policies
are default-deny JSON; no model is consulted; the core has no dependencies.

```sh
pip install "plumbgate[gui]"
plumbgate demo
```

## Start here

- [Quickstart](QUICKSTART.md): install, write a policy, test it, enforce it.
- [Connect your agent](CONNECT_YOUR_AGENT.md): Claude Desktop, Claude Code (plugin), Cursor, VS Code,
  Codex, Gemini, OpenCode, and the MCP proxy.
- [Writing policies](WRITING_POLICIES.md) and [Approvals](APPROVALS.md): the two main workflows.
- [Troubleshooting](TROUBLESHOOTING.md).

## In CI

- [GitHub Action](GITHUB_ACTION.md): lint and test policies, job summary, PR comment.
- [Reports](REPORTS.md): JUnit, Markdown, HTML and JSON from `plumbgate test`.

## More

- [Benchmark](BENCHMARK.md): how long a decision takes, measured.
- [Privacy](PRIVACY.md): no telemetry; the one network request PlumbGate makes, and how to turn it off.
- [Blog](blog.md)
- [Examples](https://github.com/plumbnote/plumbgate/tree/main/examples) ·
  [Source](https://github.com/plumbnote/plumbgate) ·
  [PyPI](https://pypi.org/project/plumbgate/) ·
  [Changelog](https://github.com/plumbnote/plumbgate/blob/main/CHANGELOG.md)

In the desktop app, press **?** for a guided tour of the screen you are on; on the command line,
`plumbgate guide`.
