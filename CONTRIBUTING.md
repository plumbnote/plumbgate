# Contributing to PlumbGate

Thanks for helping. PlumbGate is a small project; keep changes focused and tested.

## Ground rules

- **Core stays stdlib-only and Python 3.8-compatible** (`plumbgate/*.py`, CLI, `demo/`). PySide6 is an optional extra used only by `plumbgate/gui/`.
- **Default-deny is an invariant.** Do not add a way for an unlisted action to be allowed.
- **Secrets never appear in the app.** Provider data is read-only metadata; keys and tokens are stripped on load and never displayed, logged, or stored.
- **`python demo/run.py` output and CLI exit codes (0 allow, 3 request_approval, 4 deny) must not change.**
- Native desktop only: no web UI, no local server.

## Setup

```bash
python -m venv .venv
# Windows: .venv\Scripts\activate    Linux/macOS: source .venv/bin/activate
pip install -e ".[gui,dev]"
```

## Run the tests

```bash
python -m unittest discover -s tests                 # core
QT_QPA_PLATFORM=offscreen python -m pytest tests_gui # GUI, headless
python demo/run.py                                   # must be unchanged
```

On PowerShell use `$env:QT_QPA_PLATFORM = "offscreen"` before `pytest`.
GUI tests set `PLUMBGATE_HOME` and `PLUMBNOTE_HOME` to temporary directories; keep new tests off your real home directory.

## Workflow

1. Branch from `main` (`feat/...`, `fix/...`, `docs/...`). Do not push to `main`.
2. Use conventional commits (`feat:`, `fix:`, `docs:`, `test:`, `ci:`).
3. Add or update tests and `CHANGELOG.md` for user-visible changes.
4. Open a pull request. CI must be green: core on Python 3.8-3.12, GUI on Ubuntu and Windows, and the Windows PyInstaller smoke build.
5. Squash-merge once approved.

## Building the Windows exe

```powershell
./build.ps1
```

Releases are built by `.github/workflows/release.yml` when a `vX.Y.Z` tag is pushed; the tag must match `plumbgate.__version__`. See `docs/RELEASE_CHECKLIST.md`, including the privacy and secrets scan.

## Reporting security issues

Please do not open a public issue; see [SECURITY.md](SECURITY.md).
