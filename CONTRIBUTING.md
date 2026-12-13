# Contributing to PlumbGate

Thanks for helping. PlumbGate is a small project; keep changes focused and tested.

## Ground rules

- **Core stays stdlib-only and Python 3.11-compatible** (`plumbgate/*.py`, CLI, `demo/`). PySide6 is an optional extra used only by `plumbgate/gui/`.
- **Default-deny is an invariant.** Do not add a way for an unlisted action to be allowed.
- **Secrets never appear in the app.** Provider data is read-only metadata; keys and tokens are stripped on load and never displayed, logged, or stored.
- **Policy alone decides.** No model output, heuristic or parameter text may change a decision. Risk badges are reviewer hints only.
- **Fail closed.** If the policy, queue or audit log cannot be read or written, the tool does not run.
- **CLI exit codes (README, "Exit codes": 0 allow, 1 deny, 4 request_approval, 2 bad input, 3 runtime error, 130 interrupted) must not change**, and `python demo/run.py` must exit 0.
- **Security-relevant changes need an adversarial test** in `tests/test_adversarial.py` that fails without the change.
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
python demo/run.py                                   # end-to-end demo, must exit 0
```

On PowerShell use `$env:QT_QPA_PLATFORM = "offscreen"` before `pytest`.
GUI tests set `PLUMBGATE_HOME` and `PLUMBNOTE_HOME` to temporary directories; keep new tests off your real home directory.

`tests/test_examples.py` runs every command in `examples/*/README.md`, and `tests/test_docs_commands.py` checks that every `plumbgate` command and flag in `README.md` and `docs/` exists. Change a command or flag and the docs together.

## Docs site and benchmark

`docs/` is the GitHub Pages site (Jekyll, built by `.github/workflows/pages.yml`). Blog posts go in `docs/_posts/YYYY-MM-DD-title.md`.
Benchmark numbers in `docs/BENCHMARK.md` must come from a real run: `python scripts/benchmark.py --out docs/benchmark/DATE-OS.json`, with the machine stated.

## Workflow

1. Branch from `main` (`feat/...`, `fix/...`, `docs/...`). Do not push to `main`.
2. Use conventional commits (`feat:`, `fix:`, `docs:`, `test:`, `ci:`).
3. Add or update tests and `CHANGELOG.md` for user-visible changes.
4. Open a pull request. CI must be green: core on Python 3.11-3.13, GUI on Ubuntu and Windows, and the Windows PyInstaller smoke build.
5. Squash-merge once approved.

## Building the Windows exe

```powershell
./build.ps1
```

Releases are built by `.github/workflows/release.yml` when a `vX.Y.Z` tag is pushed; the tag must match `plumbgate.__version__`. See `docs/RELEASE_CHECKLIST.md`, including the privacy and secrets scan.

## Reporting security issues

Please do not open a public issue; see [SECURITY.md](SECURITY.md).
