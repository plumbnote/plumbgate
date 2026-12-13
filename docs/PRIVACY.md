---
title: Privacy
---

# Privacy

PlumbGate runs on your computer. It has **no telemetry**: no usage data, crash reports, identifiers
or analytics are collected or sent anywhere. There is no account and no server run by Plumbnote.

## What PlumbGate does on the network

| When | Request | What is sent |
|---|---|---|
| The desktop app starts, with **Settings → Updates** on (the default) | One `GET https://api.github.com/repos/plumbnote/plumbgate/releases/latest` | Nothing beyond the request itself: no token, cookie, identifier or data from your files. The headers are `Accept: application/vnd.github+json` and `User-Agent: plumbgate-update-check`. GitHub sees your IP address, as with any request. |
| You run `plumbgate update-check` | The same single request | The same |

That is all. Redirects are only followed to `api.github.com` over HTTPS. The check runs on a
background thread, so start-up never waits for it, and a failure (offline, rate limit) is silently
ignored. Nothing is downloaded or installed: when a newer release exists the status bar shows a
link to its GitHub page.

The command line never checks for updates on its own, so `plumbgate` in CI or scripts makes no
network request.

**Turn the update check off** with the **Settings → Updates** checkbox (saved in `settings.json`),
or for every PlumbGate program with the environment variable:

```sh
PLUMBGATE_NO_UPDATE_CHECK=1
```

Any value except empty or `0` turns it off; the Settings checkbox is then greyed out.

## What PlumbGate does not do on the network

- The policy engine, the gate, the approval queue, the audit log, `check`, `test`, `simulate`,
  `diff`, `lint`, `run`, `mcp`, `mcp-proxy`, `approvals`, `guide` and the reports make **no**
  network requests.
- `plumbgate run` starts the command you give it, and `plumbgate mcp-proxy` starts the MCP server
  you give it. What *those* programs do on the network is up to them.
- The installers (`install.ps1`, `install.sh`) and `pip` download PlumbGate from GitHub or PyPI when
  you run them.
- The Claude Code plugin starts the server with `uvx plumbgate mcp`, which lets uv download
  PlumbGate from PyPI the first time.
- The GitHub Action installs PlumbGate from PyPI and, when commenting is on, calls the GitHub API
  with the workflow's token to post one comment on the pull request.

## Data on your computer

Everything PlumbGate stores is in the data directory (`~/.plumbgate`, or `PLUMBGATE_HOME`):
policies, `queue.json`, `audit.jsonl` and `settings.json`. The queue and audit log contain the
tool-call parameters you send through the gate, which can include personal data; use `--redact` for
parameters that must not be stored, and see the README's "Retention" note. PlumbGate reads
`~/.plumbnote/providers.json` (from PlumbCenter) for display only: names and models, never keys.

Questions: open an issue or see [SUPPORT.md](https://github.com/plumbnote/plumbgate/blob/main/SUPPORT.md).
