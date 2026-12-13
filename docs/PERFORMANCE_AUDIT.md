---
title: Performance audit
---

# PlumbGate start-up: before and after the design system

**Question:** does moving to `plumbnote-common` (bundled fonts, shared stylesheet, Lucide icons)
slow PlumbGate's desktop app down at start-up? **Answer:** no. The window is on screen about as
fast or faster, though run-to-run noise on this machine is large.

## Method

`scripts/measure_startup.py` starts a fresh Python process per run. Each run gets a new temporary
data folder and home, update checks off, and the real Windows platform plugin (not offscreen). It
records four times from process start:

- `interp`: Python ready
- `import`: `plumbgate.gui.app` imported
- `build`: time spent building `MainWindow`
- `first_paint`: window shown and painted

Runs alternate between the old tree (`feat/plumbcheck-parity`, extracted with `git archive`) and the
new one, so background load hits both sides alike. `__pycache__` is cleared first. Run 1 of each side
is reported on its own. The median covers the warm runs.

Machine: Intel i7-13700H, Windows 11 (build 26300), CPython 3.11.8, PySide6 6.12.0, from source. The
PyInstaller exe was not measured.

## Results (ms, medians of warm runs)

| Round | Runs a side | Before first_paint | After first_paint |
|---|---|---|---|
| 1 | 21 | 2454 | 2412 |
| 2 | 15 | 3010 | 1906 |
| 3 | 15 | 2904 | 1779 |
| 4 | 15 | 2075 | 2263 |

Breakdown, as the median of rounds 2–4:

| | interp | import | build | first_paint |
|---|---|---|---|---|
| Before | 277 | 612 | 1604 | 2904 |
| After | 276 | 728 | 439 | 1906 |

## What moved

- **Import is about 0.1 s slower.** It now loads `plumbnote_common` and the bundled fonts.
- **Build is faster on most runs.** The old stylesheet named a fallback list (`"Segoe UI",
  "Helvetica Neue", sans-serif`), and resolving it made Qt scan the installed fonts on the first text
  measurement. Profiling put about 0.35 s of that on the first `QLabel`. One bundled family resolves
  in about 0.02 s. The build time still swings between about 0.3 s and 0.9 s from run to run, so one
  round in four favoured the old code.
- **`plumbgate.updater` no longer imports `urllib.request` at module level.** That saved about 0.2 s
  of the import on its own; a test keeps it that way.
- **The theme is applied once, before the pages are built,** and the stylesheet is not re-set when it
  has not changed. This mattered more for the test suite (53 s down to 25 s) than for start-up.

## Reproduce

```powershell
git archive feat/plumbcheck-parity | tar -x -C $env:TEMP\pg-before
python scripts\measure_startup.py $env:TEMP\pg-before 15 .
```
