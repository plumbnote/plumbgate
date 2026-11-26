"""Offscreen Qt fixtures for the PlumbGate GUI tests."""
from __future__ import annotations

import os
from pathlib import Path

os.environ["QT_QPA_PLATFORM"] = "offscreen"

import pytest

SHOTS = Path(__file__).resolve().parent / "_shots"


@pytest.fixture(scope="session", autouse=True)
def qapp():
    from PySide6.QtWidgets import QApplication

    app = QApplication.instance() or QApplication([])
    from plumbgate.gui.theme import install_fonts

    install_fonts(app)
    yield app


@pytest.fixture
def data_dir(tmp_path, monkeypatch):
    monkeypatch.setenv("PLUMBGATE_HOME", str(tmp_path))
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
