"""Settings: theme persistence and about."""
from __future__ import annotations

import json

from PySide6.QtWidgets import QComboBox, QLabel, QLineEdit, QListWidget, QPushButton

from plumbgate import __version__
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
    assert __version__ in page.findChild(QLabel, "versionLabel").text()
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


def test_providers_none_configured_state(data_dir, tmp_path, qapp):
    from plumbgate.gui.pages.settings_page import SettingsPage

    missing_providers = tmp_path / "missing_providers.json"
    ctx = GuiContext(data_dir=data_dir, providers_path=missing_providers)
    page = SettingsPage(ctx)
    page.show()
    qapp.processEvents()

    plist = page.findChild(QListWidget, "providersList")
    assert plist.count() == 1
    assert "none configured" in plist.item(0).text().lower()

    btn = page.findChild(QPushButton, "refreshProvidersBtn")
    assert btn is not None
    btn.click()
    qapp.processEvents()
    assert plist.count() == 1
    assert "none configured" in plist.item(0).text().lower()


def test_providers_display_and_refresh_strips_secrets(data_dir, tmp_path, qapp):
    from plumbgate.gui.pages.settings_page import SettingsPage

    providers_file = tmp_path / "providers.json"
    providers_file.write_text(
        json.dumps(
            {
                "providers": [
                    {
                        "id": "openai",
                        "name": "OpenAI",
                        "type": "openai",
                        "enabled": True,
                        "default_model": "gpt-4o-mini",
                        "api_key": "sk-TOP-SECRET-VALUE",
                        "token": "tok-NEVER-SHOW",
                        "secret": "sec-HIDDEN",
                        "password": "pw-HIDDEN",
                        "credential": "cred-HIDDEN",
                    },
                    {
                        "id": "ollama",
                        "name": "Local Ollama",
                        "type": "ollama",
                        "enabled": False,
                        "default_model": "llama3",
                    },
                ]
            }
        ),
        encoding="utf-8",
    )

    ctx = GuiContext(data_dir=data_dir, providers_path=providers_file)
    page = SettingsPage(ctx)
    page.show()
    qapp.processEvents()

    plist = page.findChild(QListWidget, "providersList")
    assert plist.count() == 2
    rows = [plist.item(i).text() for i in range(plist.count())]
    joined = "\n".join(rows)
    assert "OpenAI" in rows[0] and "openai" in rows[0] and "gpt-4o-mini" in rows[0] and "enabled" in rows[0]
    assert "Local Ollama" in rows[1] and "ollama" in rows[1] and "llama3" in rows[1] and "disabled" in rows[1]
    for secret in ("sk-TOP-SECRET-VALUE", "tok-NEVER-SHOW", "sec-HIDDEN", "pw-HIDDEN", "cred-HIDDEN"):
        assert secret not in joined

    # Add a third provider on disk and click Refresh
    providers_file.write_text(
        json.dumps(
            {
                "providers": [
                    {
                        "id": "anthropic",
                        "name": "Anthropic",
                        "type": "anthropic",
                        "enabled": True,
                        "default_model": "claude-3-5-sonnet",
                        "api_key": "sk-ant-NEVER-SHOW",
                    }
                ]
            }
        ),
        encoding="utf-8",
    )
    page.findChild(QPushButton, "refreshProvidersBtn").click()
    qapp.processEvents()

    assert plist.count() == 1
    row = plist.item(0).text()
    assert "Anthropic" in row and "claude-3-5-sonnet" in row and "enabled" in row
    assert "sk-ant-NEVER-SHOW" not in row
