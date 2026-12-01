# Changelog

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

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

[Unreleased]: https://github.com/stepan4002/plumbgate/compare/v1.1.1...HEAD
[1.1.1]: https://github.com/stepan4002/plumbgate/compare/v1.1.0...v1.1.1
[1.1.0]: https://github.com/stepan4002/plumbgate/compare/v1.0.0...v1.1.0
[1.0.0]: https://github.com/stepan4002/plumbgate/releases/tag/v1.0.0