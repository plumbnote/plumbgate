"""Settings: theme persistence and about."""
from __future__ import annotations

import json

from PySide6.QtWidgets import QComboBox, QLabel, QLineEdit

from plumbgate.gui.context import GuiContext


def test_theme_toggle_persists(ctx, qapp):
    from plumbgate.gui.pages.settings_page import SettingsPage

    page = SettingsPage(ctx)
    page.show()
    combo = page.findChild(QComboBox, "themeCombo")
    assert combo.currentText() == "System"
    combo.setCurrentText("Light")
    qapp.processEvents()
    saved = json.loads(ctx.settings_path().read_text(encoding="utf-8"))
    assert saved["theme"] == "light"
    reloaded = GuiContext(data_dir=ctx.data_dir)
    assert reloaded.theme_preference() == "light"
    assert "1.0.0" in page.findChild(QLabel, "versionLabel").text()
    assert "secrets" in page.findChild(QLabel, "aboutText").text().lower()


def test_reviewer_persists_from_settings(ctx, qapp):
    from plumbgate.gui.pages.settings_page import SettingsPage

    page = SettingsPage(ctx)
    page.findChild(QLineEdit, "reviewerDefault").setText("nina")
    qapp.processEvents()
    saved = json.loads(ctx.settings_path().read_text(encoding="utf-8"))
    assert saved["reviewer"] == "nina"


def test_corrupt_settings_do_not_crash(data_dir, qapp):
    (data_dir / "settings.json").write_text("{", encoding="utf-8")
    ctx = GuiContext(data_dir=data_dir)
    from plumbgate.gui.main_window import MainWindow

    window = MainWindow(ctx)
    window.show()
    qapp.processEvents()
    assert ctx.settings_warning
    window.show_page(3)
    banner = window.page_settings.findChild(QLabel, "banner")
    assert banner.isVisible()
    assert "corrupt" in banner.text().lower()
