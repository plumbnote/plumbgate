# PlumbGate

![PlumbGate — Gate an agent's next action](https://raw.githubusercontent.com/stepan4002/plumbgate/main/assets/logo.png)

[![CI](https://github.com/stepan4002/plumbgate/actions/workflows/ci.yml/badge.svg)](https://github.com/stepan4002/plumbgate/actions/workflows/ci.yml) [![Release](https://img.shields.io/github/v/release/stepan4002/plumbgate?style=flat-square&color=76E2AD)](https://github.com/stepan4002/plumbgate/releases/latest) [![License: MIT](https://img.shields.io/badge/license-MIT-76E2AD?style=flat-square)](https://github.com/stepan4002/plumbgate/blob/main/LICENSE) ![Python 3.8+](https://img.shields.io/badge/python-3.8%2B-76E2AD?style=flat-square) ![Zero dependencies core](https://img.shields.io/badge/core-zero%20dependencies-76E2AD?style=flat-square)

**An approval policy engine and native desktop app for agent tool calls.** Which actions can a support agent take while resolving a refund? Follow a single ticket from an order lookup to a refund request. Each action gets a decision before a tool runs.

- **Default-deny policies as JSON** — every tool call is `allow`, `request_approval`, or `deny`; anything not listed is denied.
- **Human approvals bound to one exact call** — an approval covers one `(action, params)` fingerprint and is used once.
- **Append-only audit log** — every decision, review, and execution, exportable to JSON, CSV, JSONL, or Markdown.
- **Dry-run and diff before you ship** — replay a real tool-call log against a policy and see exactly which calls a policy change affects.
- **Native desktop app** — Policy Studio, Approval Queue, and Audit Trail (Qt 6, no web server); the core is pure Python standard library.

## Install

**Windows** (PowerShell):

```powershell
irm https://raw.githubusercontent.com/stepan4002/plumbgate/main/install.ps1 | iex
```

**macOS / Linux**:

```sh
curl -fsSL https://raw.githubusercontent.com/stepan4002/plumbgate/main/install.sh | sh
```

Both need Python 3.9+. They install the latest release into a private virtualenv (`%LOCALAPPDATA%\PlumbGate` or `~/.local/share/plumbgate`), put `plumbgate` and `plumbgate-gui` on your PATH, and on Windows add a Start Menu shortcut. Read the scripts first if you like: [install.ps1](https://github.com/stepan4002/plumbgate/blob/main/install.ps1), [install.sh](https://github.com/stepan4002/plumbgate/blob/main/install.sh). Set `PLUMBGATE_VERSION=v1.1.1` to pin a version. To uninstall, delete that folder (plus `~/.local/bin/plumbgate*` or the `%LOCALAPPDATA%\PlumbGate\bin` entry in your user PATH).

Prefer pip? `pip install "plumbgate[gui] @ https://github.com/stepan4002/plumbgate/archive/refs/tags/v1.1.1.zip"`. A standalone Windows `.exe` is attached to each [release](https://github.com/stepan4002/plumbgate/releases).

## See it run

![Animated terminal output from the included PlumbGate demo](https://raw.githubusercontent.com/stepan4002/plumbgate/main/assets/preview.gif)

From the repository root, run the preview with Python 3.8 or newer. It uses the standard library and a local fixture.

```sh
python demo/run.py
```

<details>
<summary>Read the demo output</summary>

```text
read_order       allow
refund_order     request approval
delete_order     deny
```

</details>

## Explore the fixture

Allow an order lookup → Hold refunds for review → Deny an unlisted action.

Add an action to the ticket and rerun it. An action absent from the policy gets a deny decision. The preview evaluates the policy locally. Live enforcement, approval collection, audit logging, and the native desktop app are all implemented.

[Edit the sample input](https://github.com/stepan4002/plumbgate/blob/main/demo/fixture.json) · [Inspect the demo source](https://github.com/stepan4002/plumbgate/blob/main/demo/run.py)

## Desktop app

PlumbGate ships a **native PySide6 desktop app** (Qt 6 — no web UI, no localhost server, no QtWebEngine) with dark and light themes:

| Screen | What you do |
|--------|-------------|
| **Policy Studio** | Open/create/save policy files; visual rule builder with permanent `default: deny` invariant row; live validation panel; two-way raw JSON editor; action simulator with risk badge; decision test runner (`*.tests.json` import/export). |
| **Approval Queue** | Auto-refreshing inbox with status filter and sidebar pending-count badge; pretty-printed params, selectable request ID, heuristic risk badge + reasons; reviewer name + note; one-click Approve / Reject writing directly to the core queue and audit log. |
| **Audit Trail** | Searchable, filterable event table (event, decision, date range); full JSON row detail pane; export filtered views to JSON, CSV, or JSONL; read-only provider info strip. |
| **Settings / About** | Theme switcher (System / Dark / Light persisted in `settings.json`), default reviewer, data directory path, version info, and read-only provider metadata list with Refresh. |

### Screenshots

#### Policy Studio
| Dark | Light |
|------|-------|
| ![Policy Studio — Dark](https://raw.githubusercontent.com/stepan4002/plumbgate/main/assets/screenshots/policy_studio_dark.png) | ![Policy Studio — Light](https://raw.githubusercontent.com/stepan4002/plumbgate/main/assets/screenshots/policy_studio_light.png) |

#### Approval Queue
| Dark | Light |
|------|-------|
| ![Approval Queue — Dark](https://raw.githubusercontent.com/stepan4002/plumbgate/main/assets/screenshots/approval_queue_dark.png) | ![Approval Queue — Light](https://raw.githubusercontent.com/stepan4002/plumbgate/main/assets/screenshots/approval_queue_light.png) |

#### Audit Trail
| Dark | Light |
|------|-------|
| ![Audit Trail — Dark](https://raw.githubusercontent.com/stepan4002/plumbgate/main/assets/screenshots/audit_trail_dark.png) | ![Audit Trail — Light](https://raw.githubusercontent.com/stepan4002/plumbgate/main/assets/screenshots/audit_trail_light.png) |

#### Settings & About
| Dark | Light |
|------|-------|
| ![Settings — Dark](https://raw.githubusercontent.com/stepan4002/plumbgate/main/assets/screenshots/settings_dark.png) | ![Settings — Light](https://raw.githubusercontent.com/stepan4002/plumbgate/main/assets/screenshots/settings_light.png) |

### Install & launch the desktop app

Requires Python 3.9+ for PySide6:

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
| `PLUMBGATE_VERSION` | latest release tag | Installers: release tag to install |
| `PLUMBGATE_SOURCE` | the tag's GitHub zip | Installers: any pip source (path, URL) to install instead |
| `PLUMBGATE_INSTALL_DIR` | `%LOCALAPPDATA%\PlumbGate` / `~/.local/share/plumbgate` | Installers: where the private virtualenv goes |
| `PLUMBGATE_BIN_DIR` | `~/.local/bin` | `install.sh`: where the commands are linked |

## Architecture

- **Core (`plumbgate/*.py`, CLI, `demo/`)** — **Python 3.8+ standard library only**, zero GUI imports. Provides policy loading/validation/evaluation, heuristic risk assessment, atomic file-backed approval queue, append-only audit log with query/export, paths, and read-only provider metadata.
- **Desktop GUI (`plumbgate/gui/`)** — Optional `PySide6-Essentials` extra (`pip install ".[gui]"`). Calls the exact same core Python APIs directly in-process.

### Project structure

```text
plumbgate/            core engine (stdlib only)
  policy.py           policy loading, validation, first-match evaluation, decision tests
  gate.py             the gate an agent calls before running a tool
  approvals.py        file-backed approval queue (one approval = one exact call)
  audit.py            append-only JSONL audit log, query and export
  batch.py, diff.py   tool-call log simulator and policy diff
  cli.py              the `plumbgate` command
  gui/                PySide6 desktop app (pages/, widgets/, resources/)
policies/             example policy and its decision tests
demo/                 zero-install demo (`python demo/run.py`) and a sample tool-call log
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

Core works with **Python 3.8+ standard library only** (no `pip install` required from a source checkout):

```sh
# Check an action against a policy (exit codes: 0=allow, 3=request_approval, 4=deny)
python -m plumbgate check --policy policies/support-refunds.json read_order
python -m plumbgate check --policy policies/support-refunds.json refund_order
python -m plumbgate check --policy policies/support-refunds.json delete_order

# Run decision tests (exit 0 if all pass, 1 if any fail)
python -m plumbgate test policies/support-refunds.tests.json

# Manage approval queue
python -m plumbgate approvals --queue queue.json list
python -m plumbgate approvals --queue queue.json approve <id> --reviewer alice --note "verified"
python -m plumbgate approvals --queue queue.json reject <id> --reviewer bob --note "too risky"

# Run a command with policy enforcement
python -m plumbgate run --policy policies/support-refunds.json --queue queue.json --audit audit.jsonl read_order -- python -c "print('ok')"

# Dry-run a JSONL tool-call log (nothing runs, nothing is audited); --fail-on gates CI
python -m plumbgate simulate --policy policies/support-refunds.json demo/calls.jsonl --csv results.csv
python -m plumbgate simulate --policy policies/support-refunds.json demo/calls.jsonl --fail-on deny

# Diff two policies (exit 1 if they differ); --calls lists the calls whose decision changes
python -m plumbgate diff old-policy.json policies/support-refunds.json --calls demo/calls.jsonl

# Export audit log (jsonl, json, csv, or md)
python -m plumbgate audit export --audit audit.jsonl --format json
```

## Policy format

Policies are JSON files with the following structure:

```json
{
  "name": "support-refunds",
  "default": "deny",
  "rules": [
    {"action": "read_order", "decision": "allow"},
    {"action": "refund_order", "decision": "request_approval", "reason": "refunds need review"},
    {"action": "refund_eur", "decision": "allow", "match": {"currency": "EUR"}}
  ]
}
```

- **name**: Policy identifier (non-empty string).
- **default**: Must be `"deny"` (default-deny is a hard invariant; defaults to `"deny"` if omitted).
- **rules**: List of rule objects:
  - **action**: Action name (non-empty string, unique per `match` signature).
  - **decision**: One of `"allow"`, `"request_approval"`, `"deny"` (legacy `"request approval"` is accepted on load and normalized).
  - **reason**: Optional explanation string.
  - **match**: Optional object of parameter key → exact JSON primitive; rule matches only when all specified parameters equal those values.

Unlisted actions always evaluate to `deny` with reason `"no rule for action (default deny)"`.

## Approval workflow

1. Agent calls a guarded tool → policy returns `request_approval`.
2. `Gate` submits a pending request to `ApprovalQueue` and raises `ApprovalRequired(request_id)`.
3. A human reviews the request in the Desktop App (**Approval Queue**) or CLI (`approvals approve` / `reject`), recording reviewer name, timestamp, and optional note.
4. Agent retries with `approval_id=request_id` → `Gate` verifies the SHA-256 `(action, params)` fingerprint matches, consumes the approval (single-use), and runs the tool.

## Audit log

Append-only JSON Lines (`audit.jsonl`). Events recorded:
- `decision` — Policy evaluation result
- `approval_requested` — New approval request created
- `approval_approved` / `approval_rejected` — Human review decision
- `executed` — Tool executed (`outcome`: `success` or `error`)
- `blocked` — Tool blocked (denied or invalid/mismatched approval)

Query and export filtered slices via the GUI **Audit Trail**, CLI (`audit export`), or Python (`AuditLog.query(...)` + `export_entries(...)`) in `jsonl`, `json`, `csv`, or `md` (Markdown table report; fixed columns: `ts,event,action,decision,policy,request_id,reviewer,outcome,reason,params`).

> **Note**: Params are logged as given. Do not pass secrets (API keys, tokens, passwords) inside tool call parameters.

## Library usage

```python
from plumbgate import Policy, ApprovalQueue, AuditLog, Gate, ApprovalRequired

policy = Policy.load("policies/support-refunds.json")
queue = ApprovalQueue("queue.json")
audit = AuditLog("audit.jsonl")
gate = Gate(policy, queue, audit)

decision = gate.check("refund_order", {"order_id": "123", "amount": 50})

@gate.guard("refund_order")
def refund_tool(order_id: str, amount: int):
    return {"status": "refunded", "order_id": order_id}

try:
    refund_tool(order_id="123", amount=50)
except ApprovalRequired as exc:
    print(f"Needs approval: {exc.request_id}")
```

## Build from source & testing

```sh
git clone https://github.com/stepan4002/plumbgate.git
cd plumbgate
python -m venv .venv            # then activate it: .venv\Scripts\activate (Windows) or source .venv/bin/activate
pip install -e ".[gui,dev]"     # core-only: pip install -e .
```

Run core tests (Python 3.8+, stdlib only):

```sh
python -m unittest discover -s tests -v
```

Run offscreen GUI tests (Python 3.9+ with `.[gui,dev]`):

```sh
QT_QPA_PLATFORM=offscreen python -m pytest tests_gui -q
```

Build the standalone Windows desktop bundle (`dist/PlumbGate/PlumbGate.exe`) from PowerShell 5.1+:

```powershell
.\build.ps1
```

`build.ps1` creates/reuses `.venv`, installs `.[gui,dev]`, runs core + policy + offscreen GUI tests, builds `dist\PlumbGate\PlumbGate.exe` via `plumbgate.spec`, and smoke-tests `--version` and `--selftest`.

## Status & limitations

- **Windows executable signing**: `dist/PlumbGate/PlumbGate.exe` is currently unsigned, so Windows SmartScreen may show a warning on first run.
- **Storage model**: Queue (`queue.json`) and audit log (`audit.jsonl`) are local file-backed JSON/JSONL files using atomic `os.replace` writes — designed for single-machine / low-concurrency local agent workflows, not distributed multi-writer deployments.
- **Python versions**: Core engine, CLI, and `demo/run.py` support **Python 3.8+**. The PySide6 desktop GUI requires **Python 3.9+**.
- **Provider sync**: `~/.plumbnote/providers.json` integration is intentionally **read-only metadata** (display only; never writes providers or reads secrets).

## Roadmap

- [x] **Policy files and decision tests** — Load named policies and test how they handle unfamiliar actions.
- [x] **Approval queue** — Bind each approval to one request and record who reviewed it.
- [x] **Agent integration** — Enforce decisions at a supported tool boundary and export an audit record.
- [x] **Native desktop app (1.0.0)** — Policy Studio, Approval Queue, Audit Trail, Settings/About with dark/light themes, Windows PyInstaller build, and read-only provider sync.
- [x] **1.1.0** — One-line installers, `simulate` and `diff` CLI commands, batch simulator, policy templates, undo/redo, command palette, live PlumbCenter sync.
- [x] **1.1.1** — PyPI publishing, installer PATH fix.
- [ ] Signed Windows executable.

## Contributing

Contributions are welcome: see [CONTRIBUTING.md](https://github.com/stepan4002/plumbgate/blob/main/CONTRIBUTING.md) and report vulnerabilities via [SECURITY.md](https://github.com/stepan4002/plumbgate/blob/main/SECURITY.md).

## More from Plumbnote

- **[PlumbCheck](https://github.com/stepan4002/plumbcheck)**: unit tests for AI agent tool calls. PlumbGate enforces approvals at runtime; PlumbCheck proves in CI that the agent asks for them.
- All projects: [github.com/stepan4002](https://github.com/stepan4002) · [plumbnote.com](https://plumbnote.com)

Licensed under the [MIT License](https://github.com/stepan4002/plumbgate/blob/main/LICENSE). Built by [Plumbnote](https://plumbnote.com).
