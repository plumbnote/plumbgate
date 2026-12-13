# Changelog

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## 1.3.2 - 2026-12-13

### Fixed

- Desktop app: banners are always one line tall. A longer message is cut off with "…" and shown in full on hover, so a two-line message no longer pushes the New/Open/Save toolbar down.
- Desktop app: the simulator's matched rule has its own wrapping line, so a long result no longer widens the Simulator panel and moves **Send as test call**.

## 1.3.1 - 2026-12-13

### Added

- Desktop app: **Send a test call** on the empty Approval Queue, and **Send as test call** under the Policy Studio simulator. It sends a real call through the gate (queue and audit log, marked `test_call: true`), so the review flow can be tried before an agent is connected.
- Desktop app: the footer's **? Guided tour** and **Ctrl+K Commands** are now buttons, and the guided tour opens once on first run.

### Fixed

- Desktop app: "Use template" no longer leaves a template gallery open when **Templates…** was clicked twice.
- Desktop app: the simulator reports the matched rule 1-based and by name, e.g. "rule 3 (refund_order)", matching the rule table.
- Desktop app: banners keep their space, so the toolbar no longer jumps (and clicks no longer miss Save) when a message clears.
- Desktop app: the window title shows the version, and the Audit Trail no longer shows a providers line (providers are listed in Settings).

## 1.3.0 - 2026-12-13

In short: policy test reports and a GitHub Action, MCP resources and prompts, a Claude Code plugin and MCP Registry entry, guided tours, an opt-out update check, a docs site, and the desktop app on the shared Plumbnote design system (amber accent, empty states such as "Nothing waiting for review" in the Approval Queue, quicker start-up).

### Added

- **Reports:** `plumbgate test` takes several test files and writes `--format text|json|junit|md|html` (repeatable) to stdout or `--out FILE|DIR`. JUnit has one `<testcase>` per policy test. See `docs/REPORTS.md`.
- **GitHub Action** (`action.yml`): installs PlumbGate from PyPI, lints policies, runs policy tests and `check` lines, writes the job summary and reports, and can comment on the pull request. A held call keeps exit code `4`. See `docs/GITHUB_ACTION.md`.
- **MCP server:** resources (policy schema, guides, example policies), prompts (`write_policy`, `review_pending_approvals`, `explain_decision`), `instructions` in the initialize reply, and a `get_reference` tool. The MCP proxy is unchanged.
- **MCP Registry and Claude Code plugin:** `server.json` (`io.github.plumbnote/plumbgate`), the `mcp-name` marker in the README, and a plugin plus marketplace (`/plugin marketplace add plumbnote/plumbgate`).
- **Guided tours:** press `?` or F1 in the desktop app; `plumbgate guide [topic]` prints the same steps.
- **Update check:** `plumbgate update-check`, and a background check at app start-up that asks the GitHub releases API once and sends nothing else. Turn it off in Settings or with `PLUMBGATE_NO_UPDATE_CHECK=1`. See `docs/PRIVACY.md`.
- **Docs and site:** quick start, connect your agent, writing policies, approvals, troubleshooting, reports, privacy and benchmark guides in `docs/`, published as a GitHub Pages site with a blog.
- `SUPPORT.md`, `ROADMAP.md`, `CODE_OF_CONDUCT.md`, `.github/CODEOWNERS` and a question issue template.

### Changed

- **Desktop app redesign on the shared Plumbnote design system** (`plumbnote-common[qt]>=0.2.0`, now part of the `gui` extra): bundled Inter and JetBrains Mono, PlumbGate's amber accent, the shared type scale, buttons, badges, Lucide icons, and proper empty states. The Approval Queue shows "Nothing waiting for review" instead of an empty table and a blank form. The `?` guide matches the new look, and the System theme follows the OS live. See `docs/UI_AUDIT.md` and `docs/PERFORMANCE_AUDIT.md`.
- `plumbgate.updater` loads `urllib` only when it checks, so it no longer adds ~0.2 s to the desktop app's start-up.
- `policies/` moved to `examples/support-refunds/`; every example now lives in its own folder under `examples/` with a README and the exact command to run.

## [1.2.0] - Unreleased

In short: parameter constraints in policies, atomic single-use approvals that expire and can be revoked, a hash-chained audit log, `plumbgate run` bound to the exact command line, a default-deny MCP proxy, an MCP server and Claude skill, and suite-wide exit codes (held is `4`, denied `1`). Read "Upgrade notes" and the **(breaking)** items before upgrading.

### Release prep

- **Python 3.11 or newer** (3.9 and 3.10 are end-of-life). CI tests 3.11 to 3.13.
- `lint` also warns about an `allow` rule without a `params` schema (it allows any parameters) and exits `1`. The example policy constrains `read_order` and passes lint.
- Opening the approval queue removes resolved requests (used, rejected, cancelled, expired) older than 90 days from `queue.json`. Pending requests are never removed; the audit log keeps every event.
- The Audit Trail shows times in your local time zone, like its date filter.
- Documented: there is no approver PIN; approving trusts the local user account.
- The one-line installers and the pipx line install the `v1.2.0` release.
- Each release builds an unsigned MSIX for Microsoft Store submission (workflow artifact `plumbgate-msix`); see `docs/MICROSOFT_STORE.md`.
- Licence holder: Nikolas Stepan / Plumbnote. SECURITY.md: report through GitHub private vulnerability reporting; first reply within 7 days.

### Added: use it from Claude, Cursor, VS Code and terminal agents

- `plumbgate mcp`: a read-only stdio MCP server (stdlib only) with three tools: `check_call` (the policy decision for one call and the rule that decided, like `check --explain`), `list_pending_approvals` and `verify_audit`. No tool approves, rejects or cancels a request.
- `plumbgate mcp setup --client {claude-desktop,cursor,gemini,vscode,claude-code,codex,opencode}`: writes the server into Claude Desktop, Cursor or Gemini CLI config (keeps other servers, `.bak` copy, refuses a file that is not valid JSON with exit 2), or prints the snippet / command for the others. With no `--client` it lists every client and an `mcp-proxy` example, and changes nothing.
- A Claude skill (`plumbgate/skill/SKILL.md`, packaged): `plumbgate skill install` copies it to `~/.claude/skills/plumbgate/`, `plumbgate skill path` prints where it is.

### Upgrade notes (breaking)

- Exit codes follow the suite table (README, "Exit codes"). **Denied is now `1` (was `4`) and held for approval is now `4` (was `3`).** Usage and input errors (bad flags, missing or invalid policy / test / queue file, unknown request id) exit `2`; runtime errors (busy or unwritable queue or audit log, a program that cannot be found or started, an internal error) exit `3` (some were `2`); Ctrl-C exits `130`. Errors are one line on stderr; `--debug` or `PLUMB_DEBUG=1` shows the traceback. `run` and `mcp-proxy` still pass the wrapped program's own code through.

### Fixes from the simplicity review

- A `wrap` / `guard` wrapper called with a positional argument raises `TypeError` again; it had been taken as the `approval_id` and the tool ran with its defaults. `approval_id=` is keyword-only. The private alias `Gate._execute` is gone; use `Gate.execute`.
- `Gate(..., redact="name")` with a single string redacts that parameter (it was split into letters).
- A tool stopped by Ctrl-C gets an `executed` audit entry with `outcome: interrupted`; before, its spent approval had no execution record.
- `mcp-proxy` forwards a gated method's `params._meta` (such as `progressToken`) untouched and leaves it out of the policy check and the approval fingerprint, so an approved `resources/read` still matches when the client retries with a new token.
- A provider `base_url` written without a scheme (`user:pw@host/v1`) no longer shows its credentials.
- `plumbgate test` names the policy file, not the test file, when the policy is not valid JSON.
- The Approval Queue shows the saved status when a review was saved but its audit entry could not be written.
- `plumbgate demo` ends with the next two commands to try. The README opens with install (from `main`), first run and next steps.

### Strict review fixes (round 2)

Breaking changes are marked **(breaking)**.

- **`plumbgate run` binds the approval to the command line (breaking).** The argv after `--` is part of the request as the parameter `argv`: the reviewer sees it, the fingerprint and the audit log cover it, and `run` executes exactly that argv. The working directory and the resolved program path are bound too (`cwd`, `exe`), so the same argv from another directory or `PATH` is refused. File contents and environment variables are not bound. Before, an approval for one command released any other command. `--param argv=...`, `cwd=...` and `exe=...` are refused. The command line is now written to the queue and the audit log: do not put secrets on it (`--redact argv` hides it from the reviewer too).
- **`run` refuses commands it cannot bind safely.** A program not found on `PATH` is refused before anything is queued (no OS lookup at launch). On Windows a `.bat`/`.cmd` program is refused when an argument contains a `cmd.exe` metacharacter (`" % & | < > ^ !` or a line break), which could otherwise run a second command under a single-argument approval.
- `mcp-proxy` refuses messages nested too deeply to evaluate (they crashed the proxy) and the gate denies params nested deeper than 100 levels.
- **`--param k=v` is always a string (breaking).** Types were guessed (`007` became `7`), which could make a string `match` in a deny rule stop matching. Use `--param-json k=<json>` for numbers, booleans, null, lists and objects.
- **`mcp-proxy` is default-deny for every request method (breaking).** Only `initialize`, `ping`, the list methods, notifications (no `id`) and responses pass through; a `notifications/...` method with an `id` is gated, and any other method sent without an `id` is dropped and never queued. `resources/read`, `prompts/get`, `completion/complete` and other requests are evaluated with the method name as the action.
- **`Gate.execute` no longer takes `approval_id` from the params (breaking for callers that relied on it).** Params containing it are denied; pass `approval_id=` explicitly. `wrap` / `guard` wrappers still accept it as a keyword.
- **Default paths (breaking for `approvals` without `--queue`).** `run`, `mcp-proxy`, `approvals` and `audit export/verify` default `--queue` / `--audit` to the data directory the desktop app watches (`$PLUMBGATE_HOME` or `~/.plumbgate`). The proxy prints its effective paths on stderr. `run --help` and `mcp-proxy --help` work.
- **Python 3.9+ (breaking).** 3.8 is dropped (EOL, and the build backend no longer supports it).
- Malformed queue entries are skipped with a warning and kept untouched on write, instead of crashing the proxy, the GUI or `approvals list`. `approvals list` reports a corrupt queue file instead of "no requests".
- CSV exports neutralise cells that would run as spreadsheet formulas.
- The Approval Queue shows request data as plain text, never as rich text; the Risk column no longer shows a stray letter; more accessible names.
- `Gate(..., redact=[...])` / `--redact PARAM` keep named parameter values out of the audit log and queue file; approvals still bind to the real values.
- A retried held call reuses the pending request instead of adding a copy. Requests record the policy name and the rule's reason.
- If the tool ran but its audit entry cannot be written, the result is returned with a stderr warning, so callers do not retry the side effect. A review whose audit write fails says the review was saved.
- The proxy no longer hangs on a server that ignores EOF (terminate after 5 s).
- Provider `base_url` is shown without credentials, query or fragment.
- The Audit Trail date filter uses local calendar days; time columns say UTC.
- `publish.yml` runs only after a successful Release run for a version tag, re-runs the tests and demo, and pins every action to a commit SHA.
- The example policy uses parameter constraints, matching the README.

### Security

- **Approval consumption is atomic.** Every approval-queue operation now holds a cross-process file lock (`msvcrt` / `flock`). Before, two threads or processes could both consume the same approval and run the tool twice. Tested with 16 threads and 6 processes.
- **Approvals expire and can be revoked.** Requests carry `expires_at` (default one hour after submission, `ApprovalQueue(path, ttl_seconds=...)`); `cancel` withdraws a pending request or an unused approval. Requests written by older versions expire one hour after `requested_at`.
- **A corrupt `queue.json` is never overwritten.** Before, the next write replaced an unreadable queue with an empty one. Now writes are refused and guarded calls are blocked until the file is repaired.
- **Malformed calls are denied, not crashed on**: non-string action, non-object params, non-string keys, `NaN` / `Infinity`, values that are not JSON data.
- **`match` no longer treats `true` as `1`** (Python equality).
- The gate consumes the approval and writes `approval_consumed` *before* the tool runs; a crash in between spends the approval instead of allowing a second run.
- CLI: a missing or invalid policy, queue or input file exits 2 with a one-line error and runs nothing.

### Added

- **`plumbgate check --explain`**: lists each rule for the action, why it was skipped or selected (including a rule whose `params` schema turns the call into a deny), and warns when the deciding `allow` rule has no `params` schema, and that under `run` an `allow` runs whatever command is passed. The decision and exit code are the same as without the flag.
- `check` and `run` print a hint when a `--param` string fails a number/boolean type check (use `--param-json`).
- `simulate` exits 2 when the tool-call log has no call it can evaluate (an empty or unreadable log no longer passes `--fail-on`); `test` exits 2 with the file name for a test file that is not a JSON object. `run --help` and `mcp-proxy --help` show where the command goes (`-- COMMAND`).
- `plumbgate --help` has examples; a missing file reads `error: file not found: <path>` and a policy that is not JSON names the file.
- **Parameter constraints**: a rule may carry `params` (`type`, `enum`, `min`, `max`, `max_length`, `pattern`, `required`). A selected rule with invalid, missing or unexpected parameters denies; it does not fall through.
- **Hash-chained audit log**: each entry stores the previous entry's SHA-256 and its own, and is fsynced. `AuditLog.verify()`, `plumbgate audit verify` and Settings -> Audit log -> Verify report edited, removed, reordered or inserted entries, entries without a hash, and half-written lines. A log started by 1.1.x needs `--allow-legacy` (accepted only before the first chained entry) or a fresh file.
- **`plumbgate demo` / `python demo/run.py`**: end-to-end demo on the real engine (allowed, approved-then-executed-once, denied, bypass attempts, audit verification) with a simulated agent, tools and reviewer. Self-checking exit code.
- **`plumbgate mcp-proxy`**: stdio MCP gateway that gates `tools/call` (see README for what is and is not verified). It forwards exactly the evaluated arguments, refuses the reserved argument name `approval_id`, and answers with a tool error instead of exiting when the queue or audit log is unavailable.
- **`plumbgate lint`** / `Policy.lint()`: rules that can never fire because an earlier rule always matches first.
- **`plumbgate approvals cancel`**, a **Cancel / revoke** button and Cancelled / Expired filters in the Approval Queue.
- `Gate.execute(tool, action, params, approval_id=None)` as the public enforcement entry point.
- `examples/agent_tool_loop.py`: dispatcher pattern for any agent framework.
- Adversarial test suite (`tests/test_adversarial.py`): malformed parameters, unknown tools, policy conflicts, prompt-injection text, approval bypass, races with real threads and processes, crash between approve and execute, torn audit writes, audit tampering.

### Changed

- **The gate's audit event for using an approval is now `approval_consumed`.** It was recorded as `approval_approved`, the same name as the human review event. Filters or reports that counted gate consumption under `approval_approved` need updating.
- Simulation commands (`check`, `test`, `simulate`, `diff`, `lint`) print a `[SIMULATION]` note on stderr; `run` prints `[ENFORCED]` with the reason when it blocks or holds. Policy Studio's Simulator and the Approval Queue page are labelled the same way.
- `plumbgate diff` reports changed parameter constraints.
- `approvals approve|reject --audit` now records the action and params of the request, like the desktop app.
- Policy Studio keeps a rule's `params` when the rule is edited in the table (constraints themselves are edited in the JSON tab).
- Repository links moved to the `plumbnote` organisation.
- `demo/run.py` no longer prints the old three-line preview and `demo/fixture.json` is gone: that script looked decisions up in a dictionary and never used the engine.
- PyPI classifier lowered to `4 - Beta`.

## [1.1.1] - 2026-12-01

### Added

- `publish.yml` — version tags are built and uploaded to PyPI with trusted publishing (no stored token).

### Fixed

- `install.ps1` no longer expands `%VARIABLES%` in your other user PATH entries when it adds its own folder; it reads and writes the raw registry value.
- README: the Windows uninstall path rendered as `PlumbGatein`; links and images now use absolute URLs so they also work on PyPI.
- Build requirement raised to `setuptools>=77`, which the PEP 639 `license = "MIT"` field needs.

### Changed

- README: Configuration (environment variables), Project structure, from-source setup, and Contributing sections.
- CI actions updated: `checkout` v7, `setup-python` v7, `upload-artifact` v7, `download-artifact` v8.
- `.gitignore` also covers `.env` files, virtualenvs, OS files, and editor folders; unused imports removed.

## [1.1.0] - 2026-11-30

### Added

- **One-line installers** — `install.ps1` (Windows: `irm .../install.ps1 | iex`) and `install.sh` (macOS/Linux: `curl -fsSL .../install.sh | sh`) install a pinned release into a private virtualenv, put `plumbgate` and `plumbgate-gui` on PATH, and add a Start Menu shortcut on Windows. CI runs both installers on Ubuntu, macOS, and Windows.
- **`plumbgate simulate`** — CLI bridge to the batch simulator: replay a JSONL tool-call log against a policy, print per-action allow / approval / deny totals, optionally write CSV, and `--fail-on deny|request_approval` to gate CI. Nothing is executed or audited.
- **`plumbgate diff OLD NEW`** — policy diff: added, removed, and changed rules (keyed by action + match), rule-order changes, and with `--calls` every logged call whose decision changes. Exits 1 when the policies differ. Library API: `plumbgate.diff.diff_policies`.
- `plumbgate --version`.
- `demo/calls.jsonl` sample tool-call log.
- **Live PlumbCenter sync** — the app watches `~/.plumbnote/providers.json` and reloads Settings and the Audit Trail strip when it changes (also when the file is created or removed); a polling fallback covers filesystems that miss events. The `theme` in `~/.plumbnote/settings.json` is followed live and at startup, with a **Follow PlumbCenter theme** opt-out in Settings. PlumbGate still only reads these files; `PLUMBNOTE_HOME` overrides the directory.
- **Command palette** (`Ctrl+K`) — filter and run any page, theme, refresh, save/open, export, or provider-reload command from the keyboard.
- **Persistent layout** — splitter positions (Policy Studio, Approval Queue, Audit Trail) are saved in `settings.json` alongside window geometry.
- **Markdown audit export** — `md` format for `audit export --format md`, `export_entries`, and the Audit Trail Export dialog (pipes and newlines escaped).
- `release.yml` — pushing a `vX.Y.Z` tag runs the tests, builds and smoke-tests the Windows exe, and publishes a GitHub release with a zip and SHA-256 checksum. The tag must match the package version.
- `CONTRIBUTING.md` and `SECURITY.md`.
- **Policy template gallery** — Support Refunds, Infra Guardrails, and Data Export starter policies (`plumbgate.templates`), each with test cases; loaded as an unsaved policy and undoable.
- **Guided empty states** in Policy Studio, Audit Trail, Approval Queue, and the Batch tab.
- **Undo / Redo** (`Ctrl+Z`, `Ctrl+Y`, `Ctrl+Shift+Z`, toolbar buttons, command palette) for rule, decision, name, JSON, and template changes; typing collapses to one step.
- **Batch Policy Simulator** — import a JSONL tool-call log, see decisions per call and a per-action breakdown, re-run live as the policy changes, export CSV (`plumbgate.batch`; spreadsheet formula characters are neutralised in exports). Unreadable lines are reported, not fatal.
- Offscreen GUI regression tests for the above.

### Changed

- The package version is read from `plumbgate.__version__` (single source); tests, `build.ps1`, and CI compare against it instead of a hard-coded string.

## [1.0.0] - 2026-11-26

### Added

#### Native PySide6 desktop app

- **Policy Studio** — Open, create, and save policy files under the data directory; visual rule builder with action, decision, reason, and optional match columns; invariant default-deny row; live validation panel; raw JSON tab with two-way sync; policy simulator (action + params → decision, matched rule, risk badge); test runner with pass/fail rows and import/export of `*.tests.json`.
- **Approval Queue** — Inbox with status filter and auto-refresh; detail pane with params, risk badges, and reviewer workflow; Approve / Reject via core API with audit hooks.
- **Audit Trail** — Searchable, filterable event table; row detail; export filtered views (JSON, CSV, JSONL); providers metadata info strip (names/models only).
- **Settings / About** — Data directory display, version info, dark/light theme toggle (persisted in `settings.json`; follows system on first run), and a read-only **Providers** list (name, type, model, enabled) loaded from `~/.plumbnote/providers.json` with a Refresh button and a "None configured" empty state. Secrets are never read, stored, or shown.
- Entry points: `plumbgate-gui`, `python -m plumbgate.gui`; `--version` prints the version and `--selftest` builds and closes the main window headlessly (exit code 0 on success).

#### Core API 1.0.0

- **`plumbgate.paths`** — `default_data_dir()` → `~/.plumbgate` (override with `PLUMBGATE_HOME`); standard layout for `policies/`, `queue.json`, `audit.jsonl`, `settings.json`.
- **`plumbgate.risk`** — `assess(action, params)` → heuristic risk level (`low` | `medium` | `high`) and reasons for UI badges.
- **`plumbgate.policy.validate_policy_dict`** — Non-raising live validation for the policy editor (same rules as strict load; default-deny invariant).
- **`run_cases(policy, cases)`** — In-memory decision test runner for GUI and library use.
- **`AuditLog.query`** — Filter by text, events, decisions, date range, reviewer, and limit; **`export_entries`** — export a filtered slice without replacing full-file export.
- **`ApprovalQueue`** — `pending_count()`, `mtime()` for cheap GUI polling; optional `audit` on approve/reject for `approval_approved` / `approval_rejected` events.
- **`plumbgate.providers.load_provider_metadata`** — Read-only metadata from `~/.plumbnote/providers.json` (never secrets, keyring, or credentials).

#### CLI

- `check`, `test`, `approvals`, `run`, and `audit export` with stable exit codes and formats unchanged from the MVP.

#### Packaging and CI

- `pyproject.toml` version 1.0.0; optional extra `gui` (PySide6-Essentials); `dev` (pytest, PyInstaller); console and GUI entry points.
- `build.ps1` — venv, install, core + offscreen GUI tests, PyInstaller onedir build to `dist/PlumbGate/PlumbGate.exe` (multi-size Windows icon, bundled GUI resources), followed by `--version` and `--selftest` smoke checks.
- GitHub Actions — core unittest on Python 3.8–3.12; offscreen GUI tests on Ubuntu and Windows; Windows PyInstaller build that launches the built exe (`--version` must print `1.0.0`, `--selftest` must exit 0) and uploads it as an artifact. The GUI and exe jobs always run, so a missing GUI fails CI.
- `docs/RELEASE_CHECKLIST.md` — go/no-go list for releases, including a pre-release privacy and secrets scan; `scripts/capture_screenshots.py` regenerates privacy-scrubbed README screenshots (and refuses to capture if private paths appear in the widget text).

### Changed

- The decision CLI and the demo (`python demo/run.py`) are unchanged: same output, same exit codes.

### Fixed

- GUI tests tear down Qt timers and widgets cleanly, fixing a segfault at interpreter exit on Ubuntu (exit code 139) without masking the exit status.

### Known limitations

- Visual polish and accessibility work are not part of 1.0.0: table sizing in Policy Studio, sidebar icon contrast in the light theme, full keyboard navigation, screen-reader names, and high-DPI checks. README screenshots show the current UI.
- The Windows executable is unsigned.
- Provider data from `~/.plumbnote/providers.json` is display-only; PlumbGate does not call any provider.

[Unreleased]: https://github.com/plumbnote/plumbgate/compare/v1.3.0...HEAD
[1.3.0]: https://github.com/plumbnote/plumbgate/compare/v1.2.0...v1.3.0
[1.2.0]: https://github.com/plumbnote/plumbgate/compare/v1.1.1...v1.2.0
[1.1.1]: https://github.com/plumbnote/plumbgate/compare/v1.1.0...v1.1.1
[1.1.0]: https://github.com/plumbnote/plumbgate/compare/v1.0.0...v1.1.0
[1.0.0]: https://github.com/plumbnote/plumbgate/releases/tag/v1.0.0