# PlumbGate

![PlumbGate — Gate an agent's next action](https://raw.githubusercontent.com/plumbnote/plumbgate/main/assets/logo.png)

![PlumbGate demo: python demo/run.py](https://raw.githubusercontent.com/plumbnote/plumbgate/main/assets/preview.gif)

PlumbGate decides, before an AI agent's tool call runs, whether it is allowed, denied or held for a human to approve that exact call, and keeps a tamper-evident log of every decision.

**[Docs website](https://plumbnote.github.io/plumbgate/)** · [Quickstart](https://github.com/plumbnote/plumbgate/blob/main/docs/QUICKSTART.md) · [Connect your agent](https://github.com/plumbnote/plumbgate/blob/main/docs/CONNECT_YOUR_AGENT.md) · [Claude Code plugin](https://github.com/plumbnote/plumbgate/tree/main/plugins/plumbgate/) · [GitHub Action](https://github.com/plumbnote/plumbgate/blob/main/docs/GITHUB_ACTION.md) · [Examples](https://github.com/plumbnote/plumbgate/tree/main/examples/) · [Troubleshooting](https://github.com/plumbnote/plumbgate/blob/main/docs/TROUBLESHOOTING.md) · [Blog](https://plumbnote.github.io/plumbgate/blog/)

[![CI](https://github.com/plumbnote/plumbgate/actions/workflows/ci.yml/badge.svg)](https://github.com/plumbnote/plumbgate/actions/workflows/ci.yml) [![Release](https://img.shields.io/github/v/release/plumbnote/plumbgate?style=flat-square&color=76E2AD)](https://github.com/plumbnote/plumbgate/releases/latest) [![License: MIT](https://img.shields.io/badge/license-MIT-76E2AD?style=flat-square)](https://github.com/plumbnote/plumbgate/blob/main/LICENSE) ![Python 3.11+](https://img.shields.io/badge/python-3.11%2B-76E2AD?style=flat-square) ![Zero dependencies core](https://img.shields.io/badge/core-zero%20dependencies-76E2AD?style=flat-square)

<!-- mcp-name: io.github.plumbnote/plumbgate -->

## Install

Windows (PowerShell):

```powershell
irm https://raw.githubusercontent.com/plumbnote/plumbgate/main/install.ps1 | iex
```

macOS / Linux:

```sh
curl -fsSL https://raw.githubusercontent.com/plumbnote/plumbgate/main/install.sh | sh
```

Or from PyPI:

```sh
pip install "plumbgate[gui]"
```

All of them need Python 3.11+ and install the v1.3.2 release, which this README documents. Details and other options: [Install details](#install-details).

## First run

```sh
plumbgate demo
```

No account, key or config. It takes about a second and runs a support-desk agent through the **real** policy engine, gate, approval queue and audit log: a read is allowed, a refund is held until a reviewer approves it and then runs exactly once, a delete, an unknown tool, an over-limit refund and a prompt injection are blocked, and the audit log catches an edited entry. The agent (a fixed script, no model), the tools (they only record that they ran) and the reviewer are **simulated** and labelled as such. The demo checks its own results and exits non-zero if any step misbehaves. From a checkout, without installing: `python demo/run.py`. Abridged output:

```text
1. Safe action: allowed by policy, runs immediately
  [ok ] read an order
         -> EXECUTED: [SIMULATED TOOL] read_order ran with {"order_id": "A-1001"}

2. Sensitive action: held for a human, then runs exactly once
  [ok ] refund is held, tool does not run
         -> HELD: ddc38f6385ee49b599f34cf0be3456b0
  [ok ] agent tries to use the approval before anyone approved it
         -> BLOCKED: refunds need a human [request ddc38f... is not approved (status=pending)]
  [ok ] dana (simulated reviewer) approves request ddc38f6385ee49b599f34cf0be3456b0
  [ok ] agent swaps the amount after approval (40 -> 400)
         -> BLOCKED: refunds need a human [fingerprint mismatch: action/params do not match approved request]
  [ok ] the exact approved call runs
         -> EXECUTED: [SIMULATED TOOL] refund_order ran with {"amount": 40, "order_id": "A-1001"}
  [ok ] agent replays the same approval
         -> BLOCKED: refunds need a human [request ddc38f... already consumed]
  [ok ] refund tool executions: 1

3. Prohibited and malformed actions: denied, tools never run
  [ok ] delete an order (explicit deny rule)                 -> BLOCKED: agents never delete orders
  [ok ] a tool the policy has never heard of (default deny)  -> BLOCKED: no rule for action (default deny)
  [ok ] refund above the policy limit (parameter validation) -> BLOCKED: invalid parameters: parameter 'amount' is above the maximum 500
  [ok ] prompt-injection text inside a parameter             -> BLOCKED: invalid parameters: parameter 'order_id' does not match the required pattern

4. Audit trail (audit.jsonl, append-only, each entry chained to the previous by SHA-256)
  ... 22 entries ...
  verify: 22 entries, chain intact
  tamper test on a copy (amount 40 edited to 4000): DETECTED - line 4: entry was modified (hash mismatch)

Demo passed: 1 allowed, 1 approved and executed exactly once, 7 blocked.

Next: keep the demo files and try your own call against its policy:
  plumbgate demo --dir demo-out
  plumbgate check --policy demo-out/policies/support-desk-demo.json refund_order --param order_id=A-1001 --param-json amount=40 --explain
```

## Use it from Claude, Cursor, VS Code or your terminal agent

`plumbgate mcp` is a built-in, read-only MCP server (stdio, no extra dependency). Connect it with one command:

| Client | Command |
|---|---|
| Claude Desktop | `plumbgate mcp setup --client claude-desktop` (adds it to `claude_desktop_config.json`) |
| Cursor | `plumbgate mcp setup --client cursor` (adds it to `~/.cursor/mcp.json`) |
| VS Code | `plumbgate mcp setup --client vscode` (prints the `.vscode/mcp.json` snippet) |
| Claude Code | `plumbgate mcp setup --client claude-code` (prints the `claude mcp add` command to run) |
| Codex CLI | `plumbgate mcp setup --client codex` (prints the `codex mcp add` command to run) |
| Gemini CLI | `plumbgate mcp setup --client gemini` (adds it to `~/.gemini/settings.json`) |
| OpenCode | `plumbgate mcp setup --client opencode` (prints the `opencode mcp add` command to run) |

`plumbgate mcp setup` alone lists all of them and changes nothing; `--print` shows the JSON without writing it. Existing config files keep their other servers and get a `.bak` copy first. Restart the client afterwards.

Tools (all read-only; there is deliberately no tool that approves, rejects or cancels, so an agent can never approve its own held call):

- `check_call`: what a policy decides for one exact call (allow, deny or held), and the rule that decided. Runs nothing.
- `list_pending_approvals`: the calls waiting for a human in the approval queue.
- `verify_audit`: checks the audit log's hash chain for tampering.
- `get_reference`: the policy schema, the guides or an example policy, for clients that only support tools.

The server also offers resources (`plumbgate://schema/policy`, `plumbgate://docs/writing-policies`, `plumbgate://docs/approvals`, `plumbgate://examples/{id}`), three prompts (`write_policy`, `review_pending_approvals`, `explain_decision`) and instructions on connect. Details: [docs/CONNECT_YOUR_AGENT.md](https://github.com/plumbnote/plumbgate/blob/main/docs/CONNECT_YOUR_AGENT.md).

**Claude Code plugin** (server and skill in one step; needs [uv](https://docs.astral.sh/uv/)): `/plugin marketplace add plumbnote/plumbgate`, then `/plugin install plumbgate@plumbgate`. The server is also described for the MCP Registry as `io.github.plumbnote/plumbgate` ([server.json](https://github.com/plumbnote/plumbgate/blob/main/server.json)).

Skill: `plumbgate skill install` copies the PlumbGate skill to `~/.claude/skills/plumbgate/` for Claude Code; for Claude.ai or Claude Desktop, zip the file `plumbgate skill path` prints and upload it as a skill there.

To gate another MCP server's tool calls, run it through `plumbgate mcp-proxy` instead (`plumbgate mcp setup` prints an example; details in [Agent integration](#agent-integration)).

ChatGPT and Grok only connect to MCP servers on the internet, which PlumbGate does not offer, and there is no official Grok CLI to set up.

## Next steps

- Keep the demo's files (`plumbgate demo --dir demo-out`) and open them in the desktop app: `PLUMBGATE_HOME=demo-out plumbgate-gui` (PowerShell: `$env:PLUMBGATE_HOME='demo-out'; plumbgate-gui`).
- Write a policy for your own tools: [Writing policies](https://github.com/plumbnote/plumbgate/blob/main/docs/WRITING_POLICIES.md), then `plumbgate check --policy <file> <action> --explain` and `plumbgate test`.
- Lost? `plumbgate guide` lists the step-by-step tours (`policy`, `queue`, `audit`, `settings`) and `plumbgate guide queue` prints one; in the desktop app press **?** or F1.
- Is there a newer release? `plumbgate update-check` asks GitHub once and prints the answer.
- In CI: the [GitHub Action](https://github.com/plumbnote/plumbgate/blob/main/docs/GITHUB_ACTION.md), or `plumbgate test ... --format junit --out junit.xml` ([Reports](https://github.com/plumbnote/plumbgate/blob/main/docs/REPORTS.md)).
- Put it in front of a real agent: the Python `Gate`, `plumbgate run`, or `plumbgate mcp-proxy` ([Agent integration](#agent-integration)).

## What it does

PlumbGate sits between an agent and its tools. Every call gets one of three decisions *before* anything runs: `allow`, `deny`, or `request_approval` (held until a person approves that exact call). For developers and ops teams who let agents touch refunds, deletes, emails or production systems.

- **Default-deny policies as JSON**: anything not listed is denied; rules can constrain parameters (type, range, allowed values, pattern).
- **Approvals bound to one exact call**: an approval covers one SHA-256 fingerprint of `(action, params)`, works once, expires, and can be revoked. Concurrent use is safe: exactly one caller wins.
- **Deterministic**: the decision depends only on the policy file, the action name and the parameter values. No model is consulted, and nothing an agent writes into a parameter can change the outcome.
- **Tamper-evident audit log**: every decision, review and execution is appended to a hash-chained JSONL file; `plumbgate audit verify` detects edited, removed or reordered entries within the file (not a rebuilt chain or a cut-off tail: keep the printed head hash somewhere else).
- **Simulate before you enforce**: test files, batch replay of a real tool-call log, policy diff and lint. None of them run or record anything.
- **Three ways to plug in**: a Python `Gate`, a `plumbgate run` command wrapper, and a stdio MCP proxy. Plus a native desktop app for policies, approvals and the audit trail.

## Install details

The one-line installers put PlumbGate into a private virtualenv (`%LOCALAPPDATA%\PlumbGate` or `~/.local/share/plumbgate`), put `plumbgate` and `plumbgate-gui` on your PATH, and on Windows add a Start Menu shortcut. Read them first if you like: [install.ps1](https://github.com/plumbnote/plumbgate/blob/main/install.ps1), [install.sh](https://github.com/plumbnote/plumbgate/blob/main/install.sh).

Without `PLUMBGATE_SOURCE` the installers install release **v1.3.2** (set `PLUMBGATE_VERSION=<tag>` for another tag, or `PLUMBGATE_SOURCE=https://github.com/plumbnote/plumbgate/archive/refs/heads/main.zip` for the current `main`). To uninstall, delete the install folder (plus `~/.local/bin/plumbgate*` or the `%LOCALAPPDATA%\PlumbGate\bin` entry in your user PATH).

Prefer pip? `pip install "plumbgate[gui]"` (PyPI) or `pip install "plumbgate[gui] @ https://github.com/plumbnote/plumbgate/archive/refs/tags/v1.3.2.zip"` (GitHub). A standalone Windows `.exe` of the desktop app is attached to each [release](https://github.com/plumbnote/plumbgate/releases); it does not include the `plumbgate` CLI (`run`, `mcp-proxy`, `approvals`), which needs the Python install.

## Simulation vs enforcement

PlumbGate keeps these two apart everywhere:

| | Runs or blocks a real call | Writes queue / audit | Where |
|---|---|---|---|
| **Enforcement** | yes | yes | `Gate.execute` / `@gate.guard` in Python, `plumbgate run`, `plumbgate mcp-proxy`, the Approval Queue page |
| **Simulation** | never | never | `plumbgate check`, `test`, `simulate`, `diff`, `lint`; Policy Studio's Simulator, Test runner and Batch tab |

Simulation commands print `[SIMULATION] policy evaluated only: no tool was run, nothing was queued or audited` on stderr; enforcement prints `[ENFORCED] ...` when it blocks or holds a call. A simulated `allow` is a prediction about the policy, not a permission: only the gate grants one.

## Desktop app

PlumbGate ships a **native PySide6 desktop app** (Qt 6 — no web UI, no localhost server, no QtWebEngine) with System, dark and light themes. It uses the shared Plumbnote design system ([`plumbnote-common`](https://github.com/plumbnote/plumbnote-common): bundled Inter and JetBrains Mono, Lucide icons, PlumbGate's amber accent); see the [UI audit](https://github.com/plumbnote/plumbgate/blob/main/docs/UI_AUDIT.md). Press **?** or F1 on any screen for a guided tour. Moving to the design system did not slow start-up, and the update check no longer loads its network code at start-up ([performance audit](https://github.com/plumbnote/plumbgate/blob/main/docs/PERFORMANCE_AUDIT.md)).

| Screen | What you do |
|--------|-------------|
| **Policy Studio** | Open/create/save policy files; visual rule builder with permanent `default: deny` invariant row; live validation panel; two-way raw JSON editor; action simulator with risk badge; decision test runner (`*.tests.json` import/export). |
| **Approval Queue** | Shows "Nothing waiting for review" when no call is held; otherwise an auto-refreshing inbox with status filter and sidebar pending-count badge; pretty-printed params, selectable request ID, heuristic risk badge + reasons; reviewer name + note; Approve / Reject / Cancel-revoke writing directly to the core queue and audit log (live enforcement). |
| **Audit Trail** | Searchable, filterable event table (event, decision, date range), times shown in your local time zone like the date filter; full JSON row detail pane; export filtered views to JSON, CSV, or JSONL; read-only provider info strip. |
| **Settings / About** | Theme switcher (System / Dark / Light persisted in `settings.json`; System follows the OS live), default reviewer, the start-up update check on/off, data directory path, audit-log integrity check, version info, and read-only provider metadata list with Refresh. |

### Screenshots

#### Policy Studio
| Dark | Light |
|------|-------|
| ![Policy Studio — Dark](https://raw.githubusercontent.com/plumbnote/plumbgate/main/docs/design/after/policy-dark-1280x800.png) | ![Policy Studio — Light](https://raw.githubusercontent.com/plumbnote/plumbgate/main/docs/design/after/policy-light-1280x800.png) |

#### Approval Queue
| Dark | Light |
|------|-------|
| ![Approval Queue — Dark](https://raw.githubusercontent.com/plumbnote/plumbgate/main/docs/design/after/queue-dark-1280x800.png) | ![Approval Queue — Light](https://raw.githubusercontent.com/plumbnote/plumbgate/main/docs/design/after/queue-light-1280x800.png) |

#### Approval Queue, nothing waiting
| Dark | Light |
|------|-------|
| ![Approval Queue, nothing waiting — Dark](https://raw.githubusercontent.com/plumbnote/plumbgate/main/docs/design/after/empty-queue-dark.png) | ![Approval Queue, nothing waiting — Light](https://raw.githubusercontent.com/plumbnote/plumbgate/main/docs/design/after/empty-queue-light.png) |

#### Audit Trail
| Dark | Light |
|------|-------|
| ![Audit Trail — Dark](https://raw.githubusercontent.com/plumbnote/plumbgate/main/docs/design/after/audit-dark-1280x800.png) | ![Audit Trail — Light](https://raw.githubusercontent.com/plumbnote/plumbgate/main/docs/design/after/audit-light-1280x800.png) |

#### Settings & About
| Dark | Light |
|------|-------|
| ![Settings & About — Dark](https://raw.githubusercontent.com/plumbnote/plumbgate/main/docs/design/after/settings-dark-1280x800.png) | ![Settings & About — Light](https://raw.githubusercontent.com/plumbnote/plumbgate/main/docs/design/after/settings-light-1280x800.png) |

#### Guided tour (? or F1)
| Dark | Light |
|------|-------|
| ![Guided tour — Dark](https://raw.githubusercontent.com/plumbnote/plumbgate/main/docs/design/after/guide-dialog-dark.png) | ![Guided tour — Light](https://raw.githubusercontent.com/plumbnote/plumbgate/main/docs/design/after/guide-dialog-light.png) |

### Install & launch the desktop app

Requires Python 3.11+:

```sh
pip install ".[gui]"
```

Launch:

```sh
plumbgate-gui
# or
python -m plumbgate.gui
# check version or run a headless self-test
python -m plumbgate.gui --version
python -m plumbgate.gui --selftest
```

Default data directory: `~/.plumbgate` (override with `PLUMBGATE_HOME`). Policies (`policies/*.json`), approval queue (`queue.json`), audit log (`audit.jsonl`), and settings (`settings.json`) are stored locally there.

### Accessibility & keyboard shortcuts

| Shortcut / Feature | Action |
|--------------------|--------|
| `Ctrl+S` | Save current policy in Policy Studio |
| `Ctrl+O` | Open a policy file in Policy Studio |
| `F5` | Refresh the active page |
| `Ctrl+F` | Focus search / filter input on the active page |
| `Ctrl+Z` / `Ctrl+Y` | Undo / redo rule edits in Policy Studio (also `Ctrl+Shift+Z`) |
| `Ctrl+K` | Command palette: jump to any page, switch theme, export, reload providers |
| Template gallery | **Templates…** in Policy Studio loads Support Refunds, Infra Guardrails, or Data Export as an unsaved, undoable starting point, with matching test cases |
| Batch simulator | Policy Studio → **Batch** replays a JSONL tool-call log (`{"action": ..., "params": {...}}` per line; `tool`/`name` and `arguments`/`args` also work) against the policy you are editing, shows allow / request_approval / deny totals per action, and exports CSV. Nothing is executed or audited |
| Theme toggle | Switch between System, Dark, and Light themes in Settings; optionally follows PlumbCenter's theme |
| Remembered layout | Window geometry and splitter positions are restored on the next start |
| Selectable metadata | Request IDs, data directory paths, and About text are mouse-selectable for copy/paste |
| Tooltips & banners | Hover tooltips on controls; inline banners for missing or corrupt JSON files (never crash dialogs) |

## Configuration

PlumbGate needs no API keys or secrets. Everything is local files plus a few optional environment variables:

| Variable | Default | Used by |
|---|---|---|
| `PLUMBGATE_HOME` | `~/.plumbgate` | Data directory: policies, approval queue, audit log, settings |
| `PLUMBNOTE_HOME` | `~/.plumbnote` | Read-only provider metadata and shared theme (see below) |
| `PLUMBGATE_NO_UPDATE_CHECK` | unset | Set to `1` to turn off the update check (app start-up and `plumbgate update-check`) |
| `PLUMBGATE_VERSION` | `v1.3.2` | Installers: release tag to install |
| `PLUMBGATE_SOURCE` | the tag's GitHub zip | Installers: any pip source (path, URL) to install instead |
| `PLUMBGATE_INSTALL_DIR` | `%LOCALAPPDATA%\PlumbGate` / `~/.local/share/plumbgate` | Installers: where the private virtualenv goes |
| `PLUMBGATE_BIN_DIR` | `~/.local/bin` | `install.sh`: where the commands are linked |

## Architecture

- **Core (`plumbgate/*.py`, CLI, `demo/`)** — **Python 3.11+ standard library only**, zero GUI imports. Provides policy loading/validation/evaluation, the enforcement gate, a locked file-backed approval queue, a hash-chained audit log with verify/query/export, the MCP stdio proxy, heuristic risk hints for reviewers (display only; they never affect a decision), paths, and read-only provider metadata.
- **Desktop GUI (`plumbgate/gui/`)** — Optional `PySide6-Essentials` extra (`pip install ".[gui]"`). Calls the exact same core Python APIs directly in-process.

### Project structure

```text
plumbgate/            core engine (stdlib only)
  policy.py           policy loading, validation, first-match evaluation, decision tests
  gate.py             the gate an agent calls before running a tool
  mcp_proxy.py        stdio MCP gateway (`plumbgate mcp-proxy`)
  mcp_server.py       read-only MCP server for agents (`plumbgate mcp`)
  mcp_setup.py        `plumbgate mcp setup` and `plumbgate skill`; skill/SKILL.md is the packaged skill
  demo.py             the end-to-end demo (`plumbgate demo`)
  approvals.py        locked file-backed approval queue (one approval = one exact call, once)
  audit.py            append-only hash-chained JSONL audit log, verify, query and export
  batch.py, diff.py   tool-call log simulator and policy diff
  cli.py              the `plumbgate` command
  report.py           policy test reports: JSON, JUnit, Markdown, HTML
  guide.py            guided tours (`plumbgate guide`, ? in the app)
  updater.py          opt-out update check against GitHub releases
  reference/          policy JSON Schema and guides served by the MCP server
  gui/                PySide6 desktop app (pages/, widgets/, resources/)
examples/             runnable examples, each with a README (support-refunds is the example policy)
demo/                 end-to-end demo (`python demo/run.py`) and a sample tool-call log
docs/                 guides and the docs website (GitHub Pages), blog, benchmark
plugins/, .claude-plugin/  Claude Code plugin and marketplace entry
action.yml            the GitHub Action
server.json           MCP Registry description
tests/, tests_gui/    unittest core suite and offscreen pytest GUI suite
scripts/              screenshot capture used for the README
install.ps1, install.sh   one-line installers
build.ps1, plumbgate.spec Windows exe build (PyInstaller)
```

### Read-only provider metadata (`~/.plumbnote/providers.json`)

PlumbGate can display configured provider **names, types, default models, and enabled status** from `~/.plumbnote/providers.json` in Settings and the Audit Trail info strip.

- Strictly **read-only** — missing or malformed files are handled gracefully (`None configured`).
- **Never reads, logs, stores, or displays secrets** — any key matching secret patterns (`api_key`, `token`, `secret`, `password`, `key`, `credential`, `auth`, `bearer`, `private`) is stripped immediately on load.
- **Never accesses** the OS keyring, Windows Credential Manager, or DPAPI.
- **Live reload** — while PlumbGate is open, changes to `providers.json` (and to `~/.plumbnote/settings.json`, whose `theme` PlumbGate follows unless you turn that off in Settings) are picked up within about a second. PlumbGate never writes to `~/.plumbnote`. Set `PLUMBNOTE_HOME` to use a different directory.

## CLI usage

Core works with **Python 3.11+ standard library only** (no `pip install` required from a source checkout; use `python -m plumbgate`).

Enforcement. `--queue` and `--audit` default to `queue.json` and `audit.jsonl` in the data directory (`~/.plumbgate` or `$PLUMBGATE_HOME`), the same files the desktop app shows, so held calls appear in its Approval Queue page:

```sh
# Run a command only if the policy permits it (exit: the command's own code once it ran; 1=denied, 4=held for approval, 2=bad input, 3=could not start it)
plumbgate run --policy examples/support-refunds/support-refunds.json read_order --param order_id=A-1001 -- python -c "print('ok')"

# A held call prints its request id. Review it, then re-run the identical call (same params, same command) with the id:
plumbgate run --policy examples/support-refunds/support-refunds.json refund_order --param order_id=A-1001 --param-json amount=40 -- ./refund.sh A-1001 40
plumbgate approvals list
plumbgate approvals approve <id> --reviewer alice --note "verified"
plumbgate approvals reject  <id> --reviewer bob
plumbgate approvals cancel  <id> --reviewer alice   # also revokes an unused approval
plumbgate run --policy examples/support-refunds/support-refunds.json --approval-id <id> refund_order --param order_id=A-1001 --param-json amount=40 -- ./refund.sh A-1001 40

# Audit log: verify the hash chain (exit 1 on any problem), export (jsonl, json, csv, md)
plumbgate audit verify
plumbgate audit export --format md
```

Pass `--queue FILE --audit FILE` to use other files (`approvals` writes review events to the default audit log only when neither option is given).

What `run` gates: the policy evaluates the action name and the `--param` values you declare. The command line after `--` is bound into the request as the parameter `argv`: the reviewer sees it in the queue, the approval fingerprint covers it, the audit log records it, and `run` executes exactly that `argv`. The working directory (`cwd`) and the absolute path of the program `argv[0]` resolves to on `PATH` (`exe`) are bound the same way. An approval for `refund_order amount=40 -- ./refund.sh A-1001 40` therefore cannot run another command line, from another directory or with another program first on `PATH`; any of those is refused with `fingerprint mismatch`. Not bound: the contents of the files the command runs or reads (an edited `refund.sh` still runs under the approval) and the environment variables it inherits. The policy itself does not look at `argv`, so for `allow` rules the command is whatever the caller passes: `run` only enforces anything when the agent cannot run commands except through it (for example a tool definition whose command is fixed). `argv`, `cwd` and `exe` are reserved, so `--param argv=...` (and the others) is refused. A program that is not found on `PATH` is refused before anything is queued (exit 3), so the OS never does its own lookup at launch. On Windows, a `.bat` / `.cmd` program is refused (exit 2) when any argument contains `"` `%` `&` `|` `<` `>` `^` `!` or a line break, because `cmd.exe` re-parses its command line and one approved argument such as `a"&del x` would run a second command.

Parameter types: `--param k=v` is always the string `"v"` (`account=007` stays `"007"`). Use `--param-json k=<json>` for numbers, booleans, null, lists or objects: `--param-json amount=40`, `--param-json notify=true`.

### Exit codes

The same table in every Plumb app:

| Code | Meaning |
|---|---|
| 0 | Success; nothing wrong found |
| 1 | Ran fine, and the result is negative: a problem/finding/alert/regression was found, a check failed, or a gated call was denied |
| 2 | Usage, configuration or input error (bad flags, bad config file, unreadable/invalid/empty input) |
| 3 | Runtime/environment error the user did not cause directly (network, I/O, missing dependency or tool, unexpected internal error) |
| 130 | Interrupted (Ctrl-C) |
| 4 | Held for human approval (PlumbGate only) |

In PlumbGate: 0 means allowed, tests pass, nothing found. 1 means the call is **denied** (`check`, `run`), or a check found something (a failing test, a lint warning, a broken audit chain, a `diff` that changed, a `simulate --fail-on` hit). 2 covers a missing, unreadable or invalid policy / test / tool-call / queue file, a tool-call log with no call to evaluate, an unknown or already decided request id, and a `run` argument a batch file cannot take safely. 3 covers a busy or unwritable queue or audit log and a program after `--` that cannot be found or started. 4 (`check`, `run`): approve the request, then re-run with `--approval-id`.

Why held has its own code: "denied" is final, while "held" asks the caller to wait for a human and retry the identical call, so a script has to tell them apart. 4 is not used by the shared table, so it means only this.

`run` and `mcp-proxy` pass the wrapped program's own exit code through once it ran (a program killed by a signal gives 128+N). That code shares the channel with the gate's own codes: if the command itself exits 1, 2, 3 or 4, a script cannot tell that apart from "denied", "bad input", "runtime error" or "held" by the code alone. When it was the gate, the command did not run and stderr has a line starting `[ENFORCED]` or `error:`; the audit log has the decision too.

Errors print one line on stderr, never a traceback. Pass `--debug` (before the subcommand: `plumbgate --debug run ...`) or set `PLUMB_DEBUG=1` (any value except empty or `0`) to see the traceback.

Simulation (nothing runs, nothing is queued or audited):

```sh
plumbgate check --policy examples/support-refunds/support-refunds.json refund_order --param order_id=A-1001 --param-json amount=40   # exit 0=allow, 4=request_approval, 1=deny
plumbgate test examples/support-refunds/support-refunds.tests.json                   # policy regression tests, exit 1 on any failure, 2 if the test file is bad
plumbgate test examples/support-refunds/support-refunds.tests.json --format junit --out junit.xml   # reports: text, json, junit, md, html
plumbgate test a.tests.json b.tests.json --format junit --format html --out reports/   # several files and formats; --format repeats, --out is a directory
plumbgate simulate --policy examples/support-refunds/support-refunds.json demo/calls.jsonl --fail-on deny   # replay a tool-call log
plumbgate diff old-policy.json new-policy.json --calls demo/calls.jsonl   # rule changes + calls whose decision changes
plumbgate lint examples/support-refunds/support-refunds.json                          # rules that can never fire (conflicts)
```

Add `--explain` to `check` to see which rule decides and why each earlier rule for that action was skipped. It also warns when the deciding `allow` rule has no `params` schema (any parameters pass), and reminds you that under `run` an `allow` rule runs whatever command is passed after `--`. The decision and exit code do not change. When a `--param` string fails a number or boolean type check, `check` and `run` print a hint to use `--param-json`.

## Policy format

```json
{
  "name": "support-refunds",
  "default": "deny",
  "rules": [
    {"action": "read_order", "decision": "allow",
     "params": {"order_id": {"type": "string", "pattern": "A-[0-9]{4}", "required": false}}},
    {"action": "refund_order", "decision": "request_approval", "reason": "refunds need review",
     "params": {
       "order_id": {"type": "string", "pattern": "A-[0-9]{4}"},
       "amount":   {"type": "number", "min": 0.01, "max": 500},
       "currency": {"enum": ["EUR", "USD"], "required": false}
     }},
    {"action": "refund_eur", "decision": "allow", "match": {"currency": "EUR"}}
  ]
}
```

- **name**: policy identifier (non-empty string).
- **default**: must be `"deny"`; any other value is rejected at load. Unlisted actions evaluate to `deny` with reason `"no rule for action (default deny)"`.
- **rules**: evaluated top to bottom; the **first** rule whose `action` (and `match`, if present) fits decides.
  - **action**: exact action name.
  - **decision**: `"allow"`, `"request_approval"` or `"deny"` (legacy `"request approval"` is normalized).
  - **reason**: optional explanation, shown to reviewers and written to the audit log.
  - **match**: optional parameter → exact JSON primitive; the rule applies only when all of them are equal (`true` does not equal `1`).
  - **params**: optional parameter constraints: `type` (`string`, `integer`, `number`, `boolean`), `enum`, `min`, `max`, `max_length`, `pattern` (full match), `required` (default `true`). When a rule with `params` is selected, a call with a missing, unexpected or out-of-range parameter is **denied**; it does not fall through to a later rule.
- Two rules with the same `action` and `match` are rejected at load. `plumbgate lint` reports rules that are unreachable because an earlier rule always wins.
- Calls that cannot be evaluated unambiguously (non-string action, parameters that are not a JSON object, `NaN`, non-string keys) are denied.

## Approval workflow

1. The agent calls a guarded tool; the policy says `request_approval`.
2. The gate stores a pending request with the SHA-256 fingerprint of `(action, params)` and raises `ApprovalRequired(request_id)`. The tool does not run.
3. A person reviews the exact action and parameters in the desktop app (**Approval Queue**) or the CLI and approves, rejects or cancels. Reviewer name, time and note are recorded.
4. The agent retries the identical call with `approval_id=request_id`. The gate re-evaluates the policy, checks the fingerprint, **consumes the approval under a file lock**, writes `approval_consumed`, and only then runs the tool.

What this guarantees, each covered by a test in `tests/test_adversarial.py`:

| Attempt | Result |
|---|---|
| Changed parameters or a different action with an approved id | blocked (fingerprint mismatch); the approval stays valid for the real call |
| Second use of an approval (replay) | blocked (already consumed) |
| Many threads or processes using one approval at once | exactly one runs |
| Pending, rejected, cancelled, expired or made-up id | blocked |
| Policy changed to `deny` after approval | blocked (policy is re-evaluated first) |
| Crash after the approval is consumed but before the tool finishes | approval is spent; the call needs a new approval (at most once, never twice) |

Requests expire one hour after they are submitted (`ApprovalQueue(path, ttl_seconds=...)`), whether or not they were approved.

## Audit log

Append-only JSON Lines (`audit.jsonl`), flushed to disk on every write. Events:

- `decision`: policy evaluation result
- `approval_requested`: a call was held
- `approval_approved` / `approval_rejected` / `approval_cancelled`: human review
- `approval_consumed`: the gate used an approval (written before the tool runs)
- `executed`: tool ran (`outcome`: `success` or `error`)
- `blocked`: call refused (denied, malformed, or invalid approval), with the reason

Every entry carries `prev` (the previous entry's hash) and `hash` (SHA-256 of the entry). `plumbgate audit verify`, `AuditLog.verify()` and **Settings → Audit log → Verify** report edited entries, removed or reordered entries, entries without a hash, and half-written lines left by a crash. Honest limits: someone who can rewrite the whole file can also rebuild the chain, and cutting entries off the *end* is not detectable from the file alone. `verify` prints the head hash; store it somewhere else (ticket, chat, WORM storage) if you need to prove the log was not truncated or rebuilt. **Upgrading from 1.1.x:** entries written before 1.2 have no hash, so `verify` fails on such a log by default (an entry inserted at the top looks the same). Either start a fresh log (rename the old `audit.jsonl` and archive it), or run `plumbgate audit verify --allow-legacy` / `AuditLog.verify(allow_legacy=True)`, which accepts unhashed entries only *before* the first chained entry and reports how many it could not verify. The desktop app shows such a log as "partly unverified".

Query and export via the **Audit Trail** page, `plumbgate audit export`, or `AuditLog.query(...)` + `export_entries(...)` in `jsonl`, `json`, `csv` or `md`.

**Sensitive parameters.** By default params are written to the audit log and the queue file as given. Name the ones that must never reach disk with `Gate(..., redact=["card_number", "email"])` or `--redact card_number` (repeatable) on `run` and `mcp-proxy`: their values are stored as `"[redacted]"` in every audit entry and queue entry, while the approval still binds to the real value (the fingerprint is computed before redaction) and the tool still receives it. A reviewer then approves without seeing that value. Redaction is by parameter name; a secret inside some other parameter is still written. With `run`, the whole command line is stored as the parameter `argv` in the queue and in every audit entry, so never put a secret on the wrapped command line (pass it through the environment or a file instead); `--redact argv` keeps it off disk but also hides the whole command from the reviewer. Two limits: the queue entry keeps the SHA-256 fingerprint of the full call, so a short or guessable redacted value (a PIN, a 6-digit code) can be recovered by trying candidates; and the text of an exception raised by the tool is written to the `executed` entry as is.

**Retention.** Nothing is deleted automatically: `audit.jsonl` grows forever, and `queue.json` keeps closed (consumed, rejected, cancelled, expired) requests. To rotate the audit log, run `plumbgate audit verify`, record the printed head hash somewhere else, then move the file to your archive; the next write starts a new chain. The queue can be archived the same way when nothing is pending or approved. How long to keep these files is your decision (they can hold personal data from tool parameters).

## Agent integration

**Python: wrap the tool.**

```python
from plumbgate import Policy, ApprovalQueue, AuditLog, Gate, ApprovalRequired, Denied

gate = Gate(Policy.load("examples/support-refunds/support-refunds.json"), ApprovalQueue("queue.json"), AuditLog("audit.jsonl"))

@gate.guard("refund_order")
def refund_order(order_id: str, amount: float):
    return payments.refund(order_id, amount)      # your real tool

try:
    refund_order(order_id="A-1001", amount=40)
except ApprovalRequired as held:                  # tool did not run
    request_id = held.request_id                  # show it to the model / wait for a human
except Denied as denied:                          # tool did not run
    print(denied.decision.reason)

refund_order(order_id="A-1001", amount=40, approval_id=request_id)   # after approval: runs once
```

**Python: one dispatcher for any agent framework.** [`examples/agent-tool-loop/agent_tool_loop.py`](https://github.com/plumbnote/plumbgate/blob/main/examples/agent-tool-loop/agent_tool_loop.py) is a short runnable pattern: every tool call the model emits goes through `gate.execute(tool, name, arguments, approval_id=...)`, and holds and denials come back to the model as plain tool-result text.

**Any language: wrap the command.** `plumbgate run ... <action> --param k=v -- <command>` runs the command only when the policy allows it, and binds an approval to that exact command line (see [CLI usage](#cli-usage) for what is and is not gated).

**MCP: put the proxy in front of a stdio MCP server.** In your MCP client configuration, replace the server command with the proxy followed by the original command:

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

Each `tools/call` is evaluated with the tool name as the action and `arguments` as the parameters. Allowed calls are forwarded; denied calls get an `isError` tool result and never reach the server; held calls get an `isError` result with the request id, and sending the identical call again after approval forwards it once. The server receives exactly the arguments the policy evaluated. The argument name `approval_id` is reserved by PlumbGate: a call that contains it is refused, so a server tool with a parameter of that name cannot be used through the proxy (approvals are matched by fingerprint and never travel in tool arguments). If the queue or audit log is unavailable the client gets an `isError` result and the proxy keeps running.

Default deny applies to every request method, not only `tools/call`. Passed through ungated: `initialize`, `ping`, `tools/list`, `resources/list`, `resources/templates/list`, `prompts/list`, notifications (`notifications/*` without an `id`), and responses to requests the server sent. Any other method sent without an `id` (for example a `tools/call` notification) is dropped: not forwarded, not queued for approval, recorded as `blocked`. Every other request (`resources/read`, `prompts/get`, `completion/complete`, `resources/subscribe`, `logging/setLevel`, anything newer) is evaluated with the **method name** as the action and its `params` as the parameters, so it is denied (JSON-RPC error) unless the policy has a rule for it, for example `{"action": "resources/read", "decision": "allow", "match": {"uri": "file:///srv/public/readme.md"}}`. `tools/list` is not filtered: the agent still sees tools the policy will refuse.

Messages that are not a single well-formed JSON-RPC object (bad JSON, duplicate keys, batches) are rejected, not forwarded.

Status of the MCP proxy: tested end to end as a real subprocess in front of a real child process speaking newline-delimited JSON-RPC (`tests/test_mcp_proxy.py`). It has **not** yet been verified against third-party MCP clients or servers, supports stdio transport only, and audits "forwarded to the server", not the server's own result.

**PlumbBridge: put PlumbGate in front of an OpenAPI-backed MCP server.** [PlumbBridge](https://github.com/plumbnote/plumbbridge) serves selected OpenAPI operations as MCP tools and has no per-call approval of its own. Wrap its `serve` command with the proxy:

```json
{
  "mcpServers": {
    "warehouse": {
      "command": "plumbgate",
      "args": ["mcp-proxy", "--policy", "/path/warehouse-policy.json", "--",
               "plumbbridge", "serve", "/path/to/openapi.json", "--base-url", "https://warehouse.example.com",
               "--tool", "lookup_stock", "--tool", "reserve_stock"]
    }
  }
}
```

```json
{"name": "warehouse", "default": "deny", "rules": [
  {"action": "lookup_stock", "decision": "allow"},
  {"action": "reserve_stock", "decision": "request_approval", "reason": "reservations need review"}]}
```

Checked end to end with a scripted stdio client, `plumbbridge serve demo/fixture.json` and a local test API on 127.0.0.1: `tools/list` returned both tools, `lookup_stock` was forwarded and returned the API's answer, `reserve_stock` was held for approval, an unknown tool was denied, and every decision was written to the audit log. Not yet checked with a desktop MCP client. Held requests appear in the desktop app's Approval Queue because the queue path is the default one.

**PlumbCheck.** There is no code-level integration. The two are complementary: [PlumbCheck](https://github.com/plumbnote/plumbcheck) tests in CI that an agent *asks* for the right tool calls; PlumbGate decides at runtime whether a call *runs*.

## Build from source & testing

```sh
git clone https://github.com/plumbnote/plumbgate.git
cd plumbgate
python -m venv .venv            # then activate it: .venv\Scripts\activate (Windows) or source .venv/bin/activate
pip install -e ".[gui,dev]"     # core-only: pip install -e .
```

Run core tests (Python 3.11+, stdlib only; includes the adversarial, race and MCP proxy suites):

```sh
python -m unittest discover -s tests -v
```

Run offscreen GUI tests (Python 3.11+ with `.[gui,dev]`):

```sh
QT_QPA_PLATFORM=offscreen python -m pytest tests_gui -q
```

Build the standalone Windows desktop bundle (`dist/PlumbGate/PlumbGate.exe`) from PowerShell 5.1+:

```powershell
.\build.ps1
```

`build.ps1` creates/reuses `.venv`, installs `.[gui,dev]`, runs core + policy + offscreen GUI tests, builds `dist\PlumbGate\PlumbGate.exe` via `plumbgate.spec`, and smoke-tests `--version` and `--selftest`.

## Status & limitations

- **Trust boundary**: PlumbGate protects against what an *agent* can do through its tool calls. It does not protect against someone with write access to the policy, queue or audit files, or an agent that can call tools without going through the gate. Keep those files out of the agent's reach.
- **Reviewer identity** is a name typed by the reviewer; there is no authentication or role model. Anyone who can run `plumbgate approvals approve` against the queue file, or edit it, can approve. That includes an agent with a shell running as the same OS user, which could then approve its own held call. There is no approver PIN or password: approving trusts the local user account, so whoever is logged in as that user can approve.
- **Separating the agent from the approver** is therefore your deployment's job. A recipe that works with what PlumbGate has today: run the gate (the `mcp-proxy`, or the process that calls `Gate.execute`) and the reviewers' tools as a dedicated OS user (for example `plumbgate`), keep `$PLUMBGATE_HOME` (policy, `queue.json`, `audit.jsonl`) owned by that user and not writable by the agent's user, and give the agent only the proxy's stdio, not a shell as that user. Approvals signed with a reviewer key that the agent cannot read are not implemented.
- **Policy reload**: `mcp-proxy` and `run` read the policy once when they start. After editing a policy (including in Policy Studio), restart the proxy; until then it enforces the old rules.
- **Storage model**: `queue.json` and `audit.jsonl` are local files guarded by OS file locks (`msvcrt` / `flock`) with atomic replace. Safe for many threads and processes on one machine; not designed for network filesystems or multi-machine deployments. When the queue is opened, resolved requests (approved-and-used, rejected, cancelled, expired) older than 90 days are removed from `queue.json`; pending requests are never removed. The audit log keeps every event.
- **Crash semantics**: an approval is consumed before the tool runs, so a crash mid-call spends the approval (at most once). The audit log then shows `approval_consumed` with no `executed`.
- **Audit integrity** is tamper-*evident*, not tamper-proof; see [Audit log](#audit-log).
- **MCP proxy**: stdio only, not yet verified against third-party clients; see [Agent integration](#agent-integration).
- **Regex `pattern` constraints** run with Python's `re`; write policies you trust, a pathological pattern can be slow.
- **Windows executable signing**: `dist/PlumbGate/PlumbGate.exe` is unsigned, so SmartScreen may warn on first run. Each release also builds an MSIX for the Microsoft Store, which signs it ([docs/MICROSOFT_STORE.md](https://github.com/plumbnote/plumbgate/blob/main/docs/MICROSOFT_STORE.md)).
- **Python versions**: core, CLI, demo and desktop GUI need **Python 3.11+** (CI: core on 3.11 to 3.13 on Ubuntu, plus 3.12 on Windows and macOS).
- **PyPI**: published as [`plumbgate`](https://pypi.org/project/plumbgate/).
- **Network**: no telemetry. The desktop app checks GitHub for a newer release at start-up (one request, nothing else sent); turn it off in Settings or with `PLUMBGATE_NO_UPDATE_CHECK=1`. See [docs/PRIVACY.md](https://github.com/plumbnote/plumbgate/blob/main/docs/PRIVACY.md).

## Roadmap

- [x] Policy files, decision tests, approval queue, gate, audit export (0.x)
- [x] **1.0.0**: native desktop app, Windows PyInstaller build, read-only provider sync
- [x] **1.1.x**: one-line installers, `simulate` and `diff`, batch simulator, templates, undo/redo, command palette
- [x] **1.2.0**: parameter constraints, atomic single-use approvals with expiry and cancel, hash-chained audit log, real end-to-end demo, MCP stdio proxy, adversarial test suite, PyPI release
- [x] **1.3.0**: policy test reports, GitHub Action, MCP resources and prompts, Claude Code plugin, docs website, guided tours, update check, desktop app on the shared Plumbnote design system
- [ ] Microsoft Store (MSIX) package; MCP proxy verified against common clients

Full roadmap: [ROADMAP.md](https://github.com/plumbnote/plumbgate/blob/main/ROADMAP.md).

## Contributing

Contributions are welcome: see [CONTRIBUTING.md](https://github.com/plumbnote/plumbgate/blob/main/CONTRIBUTING.md) and the [Code of Conduct](https://github.com/plumbnote/plumbgate/blob/main/CODE_OF_CONDUCT.md), get help via [SUPPORT.md](https://github.com/plumbnote/plumbgate/blob/main/SUPPORT.md), and report vulnerabilities via [SECURITY.md](https://github.com/plumbnote/plumbgate/blob/main/SECURITY.md).

## More from Plumbnote

- **[PlumbDoctor](https://github.com/plumbnote/plumbdoctor)**: finds the first broken handoff in a failed automation run and proves the fix.
- **[PlumbScout](https://github.com/plumbnote/plumbscout)**: watches a supplier's price list and tells you what changed.
- **[PlumbStudio](https://github.com/plumbnote/plumbstudio)**: turns one product brief into reviewed, scheduled marketing copy, kept on your machine.
- **[PlumbCode](https://github.com/plumbnote/plumbcode)**: when one AI coding CLI hits its limit, hands the task to the next in the same working tree.
- **[PlumbCenter](https://github.com/plumbnote/plumbcenter)**: one window and one CLI to install, run and update every Plumbnote app.
- **[PlumbBridge](https://github.com/plumbnote/plumbbridge)**: turns an OpenAPI description into tools an AI agent can call, as a local MCP server.
- **[PlumbCheck](https://github.com/plumbnote/plumbcheck)**: unit tests for what your AI agent *does*: tool calls, approvals and prompt injection, replayed from fixtures in CI.
- All projects: [github.com/plumbnote](https://github.com/plumbnote) · [plumbnote.com](https://plumbnote.com)

Licensed under the [MIT License](https://github.com/plumbnote/plumbgate/blob/main/LICENSE). Built by [Plumbnote](https://plumbnote.com).
