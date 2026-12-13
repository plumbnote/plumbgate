"""Application entry point for the PlumbGate desktop UI.

``main`` reuses an existing QApplication so tests can call it without
starting a nested event loop.
"""
from __future__ import annotations

import sys
from pathlib import Path

import plumbgate
from PySide6.QtWidgets import QApplication

from plumbgate.gui.context import GuiContext
from plumbgate.gui.icons import app_icon
from plumbgate.gui.main_window import MainWindow
from plumbgate.gui.theme import install_fonts
from plumbnote_common.qt import watch_system_theme


def _data_dir_from_argv(argv: list[str]) -> Path | None:
    if "--data-dir" not in argv:
        return None
    index = argv.index("--data-dir")
    if index + 1 >= len(argv):
        raise SystemExit("plumbgate-gui: --data-dir needs a path")
    return Path(argv[index + 1])


def main(argv: list[str] | None = None) -> int:
    """Start PlumbGate. Returns the Qt exit code, or 0 when a QApplication already exists."""
    args = list(sys.argv[1:] if argv is None else argv)
    if "--version" in args or "-V" in args:
        if sys.stdout is not None:
            print(f"PlumbGate {plumbgate.__version__}")
        return 0

    selftest = "--selftest" in args
    data_dir = _data_dir_from_argv(args)
    existing = QApplication.instance()
    if existing is None:
        app = QApplication(["plumbgate-gui", *args])
    else:
        app = existing
    app.setApplicationName("PlumbGate")
    app.setOrganizationName("Plumbnote")
    app.setWindowIcon(app_icon())
    install_fonts(app)  # bundled Inter and JetBrains Mono, registered before any widget measures text
    ctx = GuiContext(data_dir=data_dir)
    window = MainWindow(ctx)  # applies the theme before it builds its widgets
    if selftest:
        window.show_page(0)
        app.processEvents()
        window.close()
        window.deleteLater()
        app.processEvents()
        return 0
    window.show()
    # "System" follows the OS live when it switches between dark and light.
    watch_system_theme(app, lambda: ctx.theme_preference() == "system" and ctx.set_theme_preference("system"))
    window.open_guide_on_first_run()  # once per data directory, the same tour as F1 / ?
    window.start_update_check()  # background thread; off in Settings or with PLUMBGATE_NO_UPDATE_CHECK
    app._plumbgate_window = window  # type: ignore[attr-defined]
    if existing is None:
        return int(app.exec())
    return 0
