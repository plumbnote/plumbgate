# PlumbGate — Release Readiness & Go/No-Go Checklist

Use this checklist before tagging a `vX.Y.Z` release or publishing a GitHub release. Every **Go/No-Go** item must be verified green on `main`.

> **Note:** Do **not** tag or publish a release without explicit sign-off from the project owner.

---

## 1. Automated Test Suite

- [ ] **Core unit tests (stdlib-only, Python 3.11–3.13, no PySide6):**
  ```sh
  python -m unittest discover -s tests -v
  ```
  - All tests pass (zero errors, zero skipped core assertions).
  - `tests/test_core_compat.py` confirms zero PySide6/PyQt imports in `plumbgate/*.py` and `from __future__ import annotations` present across all core modules.
- [ ] **Policy decision tests (exit 0):**
  ```sh
  python -m plumbgate test examples/support-refunds/support-refunds.tests.json
  ```
- [ ] **End-to-end demo (real engine, simulated agent/tools/reviewer) exits 0:**
  ```sh
  python demo/run.py
  ```
  Last line must be `Demo passed: 1 allowed, 1 approved and executed exactly once, 7 blocked.`
- [ ] **Adversarial and race suites pass on Windows and Linux** (part of the core suite: `tests/test_adversarial.py`, `tests/test_mcp_proxy.py`).
- [ ] **Installer default version** (`install.ps1`, `install.sh`, README pin) points at the tag being released.
- [ ] **PyPI trusted publisher** is registered for owner `plumbnote`, repository `plumbgate`, workflow `publish.yml`, environment `pypi` (not registered yet: PyPI allows at most 3 pending publishers per account; register it once a slot is free).
- [ ] **Offscreen GUI tests (Ubuntu + Windows, Python 3.11+):**
  ```sh
  QT_QPA_PLATFORM=offscreen python -m pytest tests_gui -q
  ```
  - Must exit cleanly with code `0` on both Ubuntu and Windows (no teardown segfault / exit 139, no `os._exit` workarounds).

---

## 2. Windows Executable Build & Smoke Verification

- [ ] **One-dir build via `build.ps1` (Windows PowerShell 5.1+):**
  ```powershell
  .\build.ps1
  ```
- [ ] **Executable & bundled resources exist:**
  - `dist\PlumbGate\PlumbGate.exe` exists.
  - `dist\PlumbGate\_internal\plumbgate\gui\resources\icon.ico` exists.
  - Multi-size `icon.ico` (16, 24, 32, 48, 64, 256px) is embedded in `PlumbGate.exe`.
- [ ] **CLI smoke flags on the built executable:**
  ```powershell
  .\dist\PlumbGate\PlumbGate.exe --version
  # Expected: PlumbGate <version> (exit 0)

  $env:QT_QPA_PLATFORM = "offscreen"
  .\dist\PlumbGate\PlumbGate.exe --selftest
  # Expected: exit 0
  ```
- [ ] **Real interactive window launch:**
  - Double-click `dist\PlumbGate\PlumbGate.exe` (without `QT_QPA_PLATFORM=offscreen`).
  - Confirm the main window opens with the PlumbGate icon, all 4 sidebar pages (**Policy Studio**, **Approval Queue**, **Audit Trail**, **Settings**) render cleanly, dark/light theme toggle works, and closing the window saves geometry and exits cleanly.

---

## 3. Clean-Machine Verification

- [ ] Test the packaged ZIP on a clean Windows machine or VM **without Python or PySide6 installed**:
  - Extract `PlumbGate-v<version>-windows-x64.zip`.
  - Launch `PlumbGate.exe` (acknowledge Windows SmartScreen prompt if unsigned).
  - Verify `~/.plumbgate` data directory is created automatically (`policies/`, `queue.json`, `audit.jsonl`, `settings.json`).
  - Verify Policy Studio simulator, Approval Queue empty state, Audit Trail, and Settings (`None configured` when `~/.plumbnote/providers.json` is absent) all work without errors or missing-DLL popups.

---

## 4. Version, License & Documentation Consistency

- [ ] `pyproject.toml`: version is dynamic (read from `plumbgate.__version__`), `license = "MIT"`, `[project.gui-scripts] plumbgate-gui = "plumbgate.gui.app:main"`.
- [ ] `plumbgate/__init__.py`: `__version__ == "<version>"`.
- [ ] `PlumbGate.exe --version` prints `PlumbGate <version>`.
- [ ] `CHANGELOG.md` has a complete `[<version>]` Keep a Changelog entry.
- [ ] `LICENSE` is MIT with `Copyright (c) 2026 Nikolas Stepan / Plumbnote`.
- [ ] `README.md` screenshots (`assets/screenshots/*_{dark,light}.png`) render properly on GitHub and all CLI/demo/test commands work verbatim.

---

## 5. Pre-Release Privacy & Secrets Scan

- [ ] **Username & absolute-path leak scan:**
  - Grep tracked code, docs, scripts, and configs for local usernames and absolute home paths (`C:\Users\`, `/home/`, `/Users/`, `AppData\Local\Temp`):
    ```sh
    git grep -in "C:\\Users"
    git grep -in "/home/"
    git grep -in "AppData"
    ```
  - Visually inspect every screenshot in `assets/screenshots/` and scan PNG bytes/metadata to ensure status bars, policy paths, and data directory labels show neutral paths (e.g., `~/.plumbgate`) with zero local username leaks.
- [ ] **No secrets or internal files in git history or working tree:**
  - Scan for API keys, bearer tokens, private keys, or credentials (`sk-`, `ghp_`, `BEGIN PRIVATE KEY`), and verify `.team/` is untracked (`git ls-files .team` returns empty).
- [ ] **Read-only provider metadata (`~/.plumbnote/providers.json`):**
  - `plumbgate/providers.py` strips all secret-like keys (`api_key`, `token`, `secret`, `password`, `key`, `credential`, `auth`, `bearer`, `private`).
  - Never accesses OS keyring, Windows Credential Manager, or DPAPI.
  - Missing or corrupt `providers.json` never crashes the GUI (`None configured`).
  - Confirm no real `providers.json` file or provider credentials exist anywhere in the repo.

---

## 6. CI Green on `main`

- [ ] Confirm all GitHub Actions jobs on `main` HEAD are **green** (`gh run list --branch main --limit 1`):
  - `Core tests (Python 3.11)`
  - `Core tests (Python 3.12)`
  - `GUI tests (ubuntu-latest)`
  - `GUI tests (windows-latest)`
  - `Windows PyInstaller smoke build` (artifact `PlumbGate-windows-onedir` uploaded)

---

## 7. Tag & GitHub Release Procedure (Run Only After Owner Approval)

1. Ensure local `main` is clean and up to date with `origin/main`:
   ```powershell
   git checkout main
   git pull --ff-only origin main
   git status
   ```
2. Build and package the Windows release archive + SHA-256 checksum:
   ```powershell
   .\build.ps1
   Compress-Archive -Path .\dist\PlumbGate\* -DestinationPath .\dist\PlumbGate-v<version>-windows-x64.zip -Force
   $hash = (Get-FileHash .\dist\PlumbGate-v<version>-windows-x64.zip -Algorithm SHA256).Hash.ToLower()
   "$hash  PlumbGate-v<version>-windows-x64.zip" | Set-Content -Encoding ascii .\dist\SHA256SUMS.txt
   ```
3. Create and push the annotated tag:
   ```powershell
   git tag -a v<version> -m "PlumbGate <version>"
   git push origin v<version>
   ```
4. Publish the GitHub Release attaching the ZIP and checksum:
   ```powershell
   gh release create v<version> `
     --title "PlumbGate <version>" `
     --notes-file CHANGELOG.md `
     .\dist\PlumbGate-v<version>-windows-x64.zip `
     .\dist\SHA256SUMS.txt
   ```

---

## 8. Known Limitations (<version>)

- **Unsigned Windows binary:** `PlumbGate.exe` is not Authenticode-signed in <version>; Windows SmartScreen may display an "Unknown publisher" prompt on first launch.
- **Local file storage:** `queue.json` and `audit.jsonl` use atomic local file writes (`os.replace`) intended for single-machine, low-concurrency agent workflows rather than distributed multi-writer deployments.
- **Python version split:** Core engine, CLI, and `demo/run.py` and the optional PySide6 desktop GUI support **Python 3.11+**.
- **Read-only provider sync:** `~/.plumbnote/providers.json` is strictly read-only metadata for display; PlumbGate does not edit provider configs or read secrets/keyring.
