# Changelog

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [1.0.0] - 2026-11-25

### Added

#### Native PySide6 desktop app

- **Policy Studio** — Open, create, and save policy files under the data directory; visual rule builder with action, decision, reason, and optional match columns; invariant default-deny row; live validation panel; raw JSON tab with two-way sync; policy simulator (action + params → decision, matched rule, risk badge); test runner with pass/fail rows and import/export of `*.tests.json`.
- **Approval Queue** — Inbox with status filter and auto-refresh; detail pane with params, risk badges, and reviewer workflow; Approve / Reject via core API with audit hooks.
- **Audit Trail** — Searchable, filterable event table; row detail; export filtered views (JSON, CSV, JSONL); providers metadata info strip (names/models only).
- **Settings / About** — Data directory display, version info, dark/light theme toggle (persisted in `settings.json`; follows system on first run).
- Entry points: `plumbgate-gui`, `python -m plumbgate.gui`.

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
- `build.ps1` — venv, install, core + offscreen GUI tests, PyInstaller onedir build.
- GitHub Actions — core unittest on Python 3.8–3.12; offscreen GUI tests on Ubuntu and Windows; Windows PyInstaller smoke artifact.

[1.0.0]: https://github.com/stepan4002/plumbgate/releases/tag/v1.0.0