"""In-app guide (? / F1) and the background update check."""
from __future__ import annotations

from PySide6.QtCore import QObject
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QWidget

from plumbgate import updater
from plumbgate.guide import TOURS


def _window(ctx):
    from plumbgate.gui.main_window import MainWindow

    window = MainWindow(ctx)
    window.resize(1200, 760)
    window.show()
    QApplication.processEvents()
    return window


def test_shortcuts_and_palette_command_exist(ctx):
    window = _window(ctx)
    assert window.findChild(QObject, "shortcutGuide").key().toString() == "?"
    assert window.findChild(QObject, "shortcutHelp").key().toString() == "F1"
    assert "guide" in {c.id for c in window.commands()}


def test_every_tour_step_points_at_a_real_widget(ctx):
    window = _window(ctx)
    for key, tour in TOURS.items():
        for step in tour.steps:
            if step.widget:
                assert window.findChild(QWidget, step.widget) is not None, (key, step.widget)


def test_guide_opens_for_current_page_and_walks_steps(ctx):
    window = _window(ctx)
    window.show_page(2)
    dialog = window.open_guide()
    assert dialog.tour is TOURS["audit"]
    steps = TOURS["audit"].steps
    for i, step in enumerate(steps):
        assert dialog.counter.text() == f"Step {i + 1} of {len(steps)}"
        assert window.stack.currentIndex() == step.page
        QTest.qWait(10)
        if step.widget:
            assert dialog.target() is not None
            assert dialog.outline.isVisible()
        dialog.btn_next.click()
    assert not dialog.isVisible()
    assert not dialog.outline.isVisible()


def test_update_check_shows_a_newer_release(ctx, monkeypatch):
    monkeypatch.delenv(updater.ENV_VAR, raising=False)
    fake = updater.UpdateResult("1.2.0", "9.0.0", "https://github.com/plumbnote/plumbgate/releases/tag/v9.0.0",
                                True, "PlumbGate 9.0.0 is available")
    monkeypatch.setattr(updater, "check", lambda: fake)
    window = _window(ctx)
    thread = window.start_update_check()
    assert thread is not None
    thread.join(5)
    for _ in range(50):
        QApplication.processEvents()
        if window.status_update.isVisible():
            break
        QTest.qWait(10)
    assert window.status_update.isVisible()
    assert "9.0.0" in window.status_update.text()


def test_update_check_off_by_setting_or_env(ctx, monkeypatch):
    monkeypatch.setattr(updater, "check", lambda: (_ for _ in ()).throw(AssertionError("network used")))
    monkeypatch.delenv(updater.ENV_VAR, raising=False)
    ctx.set_check_updates(False)
    window = _window(ctx)
    assert window.start_update_check() is None
    ctx.set_check_updates(True)
    monkeypatch.setenv(updater.ENV_VAR, "1")
    assert window.start_update_check() is None


def test_settings_checkbox_persists(ctx, monkeypatch):
    from plumbgate.gui.context import GuiContext

    monkeypatch.delenv(updater.ENV_VAR, raising=False)
    window = _window(ctx)
    box = window.findChild(QWidget, "updateCheck")
    window.page_settings._sync_theme_widgets()
    assert box.isEnabled() and box.isChecked()
    box.setChecked(False)
    ctx.flush()
    assert GuiContext(data_dir=ctx.data_dir).check_updates() is False
