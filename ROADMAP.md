# Roadmap

What is done, what is next, and what is deliberately out of scope. Dates are not promised.

## Done

- **0.x**: policy files, decision tests, approval queue, gate, audit export.
- **1.0**: native desktop app, Windows PyInstaller build, read-only provider metadata from PlumbCenter.
- **1.1**: one-line installers, `simulate` and `diff`, batch simulator, templates, undo/redo, command palette.
- **1.2**: parameter constraints, single-use approvals with expiry and revoke, hash-chained audit log,
  `run` bound to the exact command line, default-deny MCP proxy, read-only MCP server and Claude
  skill, suite-wide exit codes, PyPI package.

## Next (unreleased, on `main` or in review)

- Policy test reports: JUnit, Markdown, HTML and JSON (`plumbgate test --format/--out`).
- A GitHub Action that lints and tests policies, writes a job summary and comments on the PR.
- MCP server resources (policy schema, guides, examples), prompts and a `get_reference` tool.
- Claude Code plugin, MCP Registry listing, docs website.
- Guided tours: `plumbgate guide` and **?** in the desktop app.
- Opt-out update check in the desktop app.

## Later

- MCP proxy verified against common third-party MCP clients and servers.
- Microsoft Store (MSIX) listing.
- Streamable HTTP transport for the MCP proxy.

## Not planned

- A hosted service, accounts or telemetry.
- Letting a model, a heuristic or text inside a parameter change a decision.
- An "allow by default" mode.

Ideas and votes: open a [feature request](https://github.com/plumbnote/plumbgate/issues/new?template=feature_request.yml).
