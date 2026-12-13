"""Offscreen Qt fixtures for the PlumbGate GUI tests."""
from __future__ import annotations

import gc
import os
from pathlib import Path

os.environ["QT_QPA_PLATFORM"] = "offscreen"
os.environ["PLUMBGATE_NO_UPDATE_CHECK"] = "1"  # no test may reach GitHub; test_parity_gui opts back in with a fake

import pytest

SHOTS = Path(__file__).resolve().parent / "_shots"
_QAPP_KEEPALIVE = None


def _teardown_widgets(app) -> None:
    """Stop timers and close all top-level widgets cleanly before GC."""
    from PySide6.QtCore import QTimer

    if hasattr(app, "_plumbgate_window"):
        try:
            delattr(app, "_plumbgate_window")
        except Exception:
            pass
    for widget in list(app.topLevelWidgets()):
        for timer in widget.findChildren(QTimer):
            if timer.isActive():
                timer.stop()
        stop = getattr(widget, "stop_timers", None)
        if callable(stop):
            stop()
        widget.close()
        widget.deleteLater()
    app.processEvents()
    gc.collect()
    app.processEvents()


@pytest.fixture(scope="session", autouse=True)
def qapp():
    global _QAPP_KEEPALIVE
    from PySide6.QtWidgets import QApplication

    app = QApplication.instance() or QApplication([])
    _QAPP_KEEPALIVE = app
    from plumbgate.gui.theme import install_fonts

    install_fonts(app)
    yield app
    _teardown_widgets(app)
    app.closeAllWindows()
    app.processEvents()
    gc.collect()
    app.processEvents()


@pytest.fixture(autouse=True)
def _cleanup_after_test(qapp):
    yield
    _teardown_widgets(qapp)


@pytest.fixture
def data_dir(tmp_path, monkeypatch):
    monkeypatch.setenv("PLUMBGATE_HOME", str(tmp_path))
    monkeypatch.setenv("PLUMBNOTE_HOME", str(tmp_path / "plumbnote_home"))
    (tmp_path / "policies").mkdir(parents=True, exist_ok=True)
    return tmp_path


@pytest.fixture
def ctx(data_dir, qapp):
    from plumbgate.gui.context import GuiContext

    return GuiContext(data_dir=data_dir)


def grab(widget, name: str) -> Path:
    from PySide6.QtTest import QTest
    from PySide6.QtWidgets import QApplication

    widget.resize(1200, 760)
    widget.show()
    QApplication.processEvents()
    QTest.qWait(40)
    pixmap = widget.grab()
    if pixmap.isNull() or pixmap.width() < 10:
        raise AssertionError(f"grab failed for {name}")
    SHOTS.mkdir(parents=True, exist_ok=True)
    path = SHOTS / f"{name}.png"
    if not pixmap.save(str(path)):
        raise AssertionError(f"could not save {path}")
    return path
