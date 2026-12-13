"""Measure PlumbGate's time to first painted window from source. See docs/PERFORMANCE_AUDIT.md.

    python scripts/measure_startup.py <repo_root> <runs> [<other_repo_root> ...]

Each run is a fresh `python` process that imports `plumbgate.gui.app`, patches `MainWindow.show` to
note when the first frame has been painted (processEvents after show), then quits. With several repo
roots the runs alternate between them, so both sides see the same machine state. The data directory
is a temporary folder (`--data-dir`) and the update check is off, so nothing real is read or written
and nothing goes to the network. Uses the real platform plugin (QT_QPA_PLATFORM is removed).
Run 1 of each root follows a deleted __pycache__ and is reported separately.
"""
from __future__ import annotations

import json
import os
import shutil
import statistics
import subprocess
import sys
import tempfile
import time
from pathlib import Path

CHILD = r'''
import os, sys, time, json
t_enter = time.time()
sys.path.insert(0, sys.argv[1])
import plumbgate.gui.app as appmod
from plumbgate.gui import main_window
t_import = time.time()
from PySide6.QtWidgets import QApplication
from PySide6.QtCore import QTimer
orig_show = main_window.MainWindow.show
marks = {}
def show(self):
    marks.setdefault("ctor_done", time.time())
    orig_show(self)
    if "painted" not in marks:
        QApplication.processEvents()
        marks["painted"] = time.time()
        print(json.dumps({"enter": t_enter, "import_done": t_import, **marks}), flush=True)
        QTimer.singleShot(0, QApplication.instance().quit)
main_window.MainWindow.show = show
appmod.MainWindow = main_window.MainWindow
sys.exit(appmod.main(["--data-dir", sys.argv[2]]))
'''


def run_once(root: Path, tmp: Path, script: Path, env: dict) -> dict | None:
    data = Path(tempfile.mkdtemp(dir=tmp))
    t_spawn = time.time()
    proc = subprocess.run([sys.executable, str(script), str(root), str(data)], env=env,
                          capture_output=True, text=True, timeout=120)
    lines = [line for line in proc.stdout.splitlines() if line.startswith("{")]
    if not lines:
        print("child failed:", proc.stderr[-2000:], file=sys.stderr)
        return None
    m = json.loads(lines[-1])
    return {
        "interp_ms": (m["enter"] - t_spawn) * 1000,
        "import_ms": (m["import_done"] - m["enter"]) * 1000,
        "build_ms": (m["ctor_done"] - m["import_done"]) * 1000,
        "first_paint_ms": (m["painted"] - t_spawn) * 1000,
    }


def summarise(rows: list[dict]) -> dict:
    first, rest = rows[0], rows[1:] or rows
    return {
        "first_run": {k: round(v) for k, v in first.items()},
        "warm_median": {k: round(statistics.median(r[k] for r in rest)) for k in first},
        "warm_min": {k: round(min(r[k] for r in rest)) for k in first},
        "runs": len(rows),
    }


def main(argv: list[str]) -> int:
    if len(argv) < 2:
        print(__doc__)
        return 2
    runs = int(argv[1])
    roots = [Path(argv[0]).resolve()] + [Path(a).resolve() for a in argv[2:]]
    tmp = Path(tempfile.mkdtemp(prefix="pgprobe-"))
    env = dict(os.environ, PLUMBGATE_NO_UPDATE_CHECK="1", PLUMBGATE_HOME=str(tmp / "home"),
               PLUMBNOTE_HOME=str(tmp / "plumbnote"))
    env.pop("QT_QPA_PLATFORM", None)
    script = tmp / "child.py"
    script.write_text(CHILD, encoding="utf-8")
    for root in roots:
        for cache in (root / "plumbgate").rglob("__pycache__"):
            shutil.rmtree(cache, ignore_errors=True)
    rows: dict[Path, list[dict]] = {root: [] for root in roots}
    try:
        for _ in range(runs):
            for root in roots:
                row = run_once(root, tmp, script, env)
                if row:
                    rows[root].append(row)
                time.sleep(0.3)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    print(json.dumps({str(root): summarise(r) for root, r in rows.items() if r}, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
