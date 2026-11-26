"""Milestone B: live PlumbCenter sync, command palette, persisted layout."""
from __future__ import annotations

import json

from PySide6.QtTest import QTest
from PySide6.QtWidgets import QCheckBox, QListWidget, QSplitter

from plumbgate.audit import AuditLog
from plumbgate.gui.context import GuiContext


def _pc(tmp_path):
    home = tmp_path / "plumbnote_home"
    home.mkdir(exist_ok=True)
    return home


def _wait_until(qapp, predicate, timeout_ms=4000):
    waited = 0
    while waited < timeout_ms:
        qapp.processEvents()
        if predicate():
            return True
        QTest.qWait(50)
        waited += 50
    return predicate()


def _write_providers(path, names):
    providers = [
        {"id": n, "name": n, "type": "x", "default_model": "m", "api_key": "sk-SECRET"} for n in names
    ]
    path.write_text(json.dumps({"providers": providers}), encoding="utf-8")


def test_providers_file_change_reloads_live(data_dir, tmp_path, qapp):
    from plumbgate.gui.main_window import MainWindow

    home = _pc(tmp_path)
    providers = home / "providers.json"
    ctx = GuiContext(data_dir=data_dir)
    window = MainWindow(ctx)
    window.show()
    window.show_page(3)
    plist = window.page_settings.findChild(QListWidget, "providersList")
    assert "none configured" in plist.item(0).text().lower()

    _write_providers(providers, ["Alpha"])
    assert _wait_until(qapp, lambda: plist.count() == 1 and "Alpha" in plist.item(0).text())

    _write_providers(providers, ["Alpha", "Beta"])
    assert _wait_until(qapp, lambda: plist.count() == 2)
    assert "sk-SECRET" not in "\n".join(plist.item(i).text() for i in range(plist.count()))

    providers.unlink()
    assert _wait_until(qapp, lambda: "none configured" in plist.item(0).text().lower())
    window.close()


def test_plumbcenter_theme_sync_and_opt_out(data_dir, tmp_path, qapp):
    from plumbgate.gui.main_window import MainWindow

    home = _pc(tmp_path)
    pc_settings = home / "settings.json"
    ctx = GuiContext(data_dir=data_dir)
    window = MainWindow(ctx)
    window.show()
    assert ctx.theme_preference() == "system"

    pc_settings.write_text(json.dumps({"theme": "light"}), encoding="utf-8")
    assert _wait_until(qapp, lambda: ctx.theme_preference() == "light")
    pc_settings.write_text(json.dumps({"theme": "dark"}), encoding="utf-8")
    assert _wait_until(qapp, lambda: ctx.theme_preference() == "dark")
    assert window.page_settings.theme_combo.currentData() == "dark"

    # junk values are ignored
    pc_settings.write_text(json.dumps({"theme": "neon"}), encoding="utf-8")
    QTest.qWait(400)
    pc_settings.write_text("{not json", encoding="utf-8")
    QTest.qWait(400)
    assert ctx.theme_preference() == "dark"

    # opt-out
    box = window.page_settings.findChild(QCheckBox, "syncThemeCheck")
    box.setChecked(False)
    pc_settings.write_text(json.dumps({"theme": "light"}), encoding="utf-8")
    QTest.qWait(600)
    assert ctx.theme_preference() == "dark"
    saved = json.loads(ctx.settings_path().read_text(encoding="utf-8"))
    assert saved["sync_plumbcenter_theme"] is False
    # PlumbGate never writes into the PlumbCenter directory
    assert json.loads(pc_settings.read_text(encoding="utf-8")) == {"theme": "light"}
    window.close()


def test_plumbcenter_theme_adopted_at_startup(data_dir, tmp_path, qapp):
    from plumbgate.gui.main_window import MainWindow

    (_pc(tmp_path) / "settings.json").write_text(json.dumps({"theme": "dark"}), encoding="utf-8")
    ctx = GuiContext(data_dir=data_dir)
    window = MainWindow(ctx)
    assert ctx.theme_preference() == "dark"
    window.close()


def test_missing_plumbnote_dir_is_fine(data_dir, qapp):
    from plumbgate.gui.main_window import MainWindow

    ctx = GuiContext(data_dir=data_dir)
    window = MainWindow(ctx)
    window.show()
    qapp.processEvents()
    assert ctx.check_external() is False
    window.close()


def test_palette_filters_and_runs(data_dir, qapp):
    from plumbgate.gui.main_window import MainWindow
    from plumbgate.gui.palette import CommandPalette

    window = MainWindow(GuiContext(data_dir=data_dir))
    window.show()
    palette = CommandPalette(window.commands(), window)
    assert "go.audit" in palette.visible_ids()
    palette.query.setText("audit")
    ids = palette.visible_ids()
    assert "go.audit" in ids and "go.settings" not in ids
    palette.query.setText("stgs")  # subsequence of "Go to Settings"
    assert palette.visible_ids()[0] == "go.settings"
    assert palette.run_selected() is True
    assert window.current_page() is window.page_settings
    palette.query.setText("zzzzqq")
    assert palette.visible_ids() == []
    assert palette.run_selected() is False
    window.close()


def test_palette_theme_command_and_shortcut(data_dir, qapp):
    from plumbgate.gui.main_window import MainWindow
    from PySide6.QtGui import QKeySequence

    ctx = GuiContext(data_dir=data_dir)
    window = MainWindow(ctx)
    assert window.shortcut_palette.key() == QKeySequence("Ctrl+K")
    next(c for c in window.commands() if c.id == "theme.light").run()
    assert ctx.theme_preference() == "light"
    window.close()


def test_geometry_and_splitters_persist(data_dir, qapp):
    from plumbgate.gui.main_window import MainWindow

    ctx = GuiContext(data_dir=data_dir)
    window = MainWindow(ctx)
    window.resize(1100, 700)
    window.show_page(2)
    window.show()
    qapp.processEvents()
    split = window.page_audit.findChild(QSplitter, "splitter_audit")
    assert split is not None
    split.setSizes([300, 700])
    split.splitterMoved.emit(300, 1)
    before = (window.width(), window.height())
    window.close()  # flushes settings

    saved = json.loads(ctx.settings_path().read_text(encoding="utf-8"))
    assert saved["geometry"]
    assert saved["splitters"]["audit"]

    ctx2 = GuiContext(data_dir=data_dir)
    window2 = MainWindow(ctx2)
    window2.show()
    window2.show_page(2)
    qapp.processEvents()
    # restoreGeometry clamps to the (small) offscreen screen, so compare the height,
    # which fits, and check the default 760px height was replaced by the saved one.
    assert window2.height() == before[1] != 760
    split2 = window2.page_audit.findChild(QSplitter, "splitter_audit")
    sizes = split2.sizes()
    assert sizes[0] < sizes[1]
    window2.close()


def test_corrupt_splitter_settings_ignored(data_dir, qapp):
    from plumbgate.gui.main_window import MainWindow

    bad = {"splitters": {"audit": "zz", "queue": 5}, "geometry": 3}
    (data_dir / "settings.json").write_text(json.dumps(bad), encoding="utf-8")
    window = MainWindow(GuiContext(data_dir=data_dir))
    window.show()
    qapp.processEvents()
    window.close()


def test_audit_markdown_export_from_gui(data_dir, qapp, monkeypatch, tmp_path):
    from plumbgate.gui.pages import audit_trail
    from plumbgate.gui.pages.audit_trail import AuditTrailPage

    ctx = GuiContext(data_dir=data_dir)
    AuditLog(ctx.audit_path()).record(
        "decision", action="a|b", decision="deny", reason="line1\nline2 | pipe"
    )
    page = AuditTrailPage(ctx)
    page.show()
    out = tmp_path / "report.md"
    monkeypatch.setattr(audit_trail, "save_file_dialog", lambda *a, **k: (str(out), "Markdown (*.md)"))
    page.export_view()
    text = out.read_text(encoding="utf-8")
    assert text.startswith("# PlumbGate audit log")
    assert "| ts | event |" in text
    assert "a\\|b" in text and "line1 line2 \\| pipe" in text
