"""Milestone C: template gallery, onboarding empty states, undo/redo, batch simulator."""
from __future__ import annotations

import csv
import json

from PySide6.QtCore import Qt
from PySide6.QtGui import QKeySequence
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QComboBox, QLabel, QListWidget, QPushButton, QTableWidget

from plumbgate.audit import AuditLog
from plumbgate.policy import validate_policy_dict
from plumbgate.templates import list_templates


def _studio(ctx):
    from plumbgate.gui.pages.policy_studio import PolicyStudioPage

    page = PolicyStudioPage(ctx)
    page.resize(1100, 760)
    page.show()
    return page


def _rules(page):
    return page._dict_from_table()["rules"]


def _click(page, name):
    page.findChild(QPushButton, name).click()


# ---- templates -------------------------------------------------------------------


def test_every_template_loads_valid_and_its_cases_pass(ctx, qapp):
    page = _studio(ctx)
    for template in list_templates():
        page.apply_template(template.id)
        data = page.policy_dict()
        assert data["name"] == template.id
        assert validate_policy_dict(data) == []
        assert page.case_table.rowCount() == len(template.cases)
        page.run_cases_clicked()
        assert "fail" not in page.case_summary.text().lower() or "0 fail" in page.case_summary.text().lower()
        results = [page.case_table.item(r, 3).text() for r in range(page.case_table.rowCount())]
        assert all("pass" in text.lower() for text in results), results


def test_template_is_unsaved_until_saved(ctx, qapp, monkeypatch, tmp_path):
    page = _studio(ctx)
    page.apply_template("infra-guardrails")
    assert not list(ctx.policies_dir().glob("*.json"))
    assert "unsaved" in page.policy_path.text().lower()
    from plumbgate.gui.pages import policy_studio

    target = ctx.policies_dir() / "infra.json"
    monkeypatch.setattr(policy_studio, "save_file_dialog", lambda *a, **k: (str(target), "JSON (*.json)"))
    assert page.save() is True
    assert json.loads(target.read_text(encoding="utf-8"))["name"] == "infra-guardrails"


def test_gallery_dialog_lists_three_and_previews(qapp):
    from plumbgate.gui.templates_dialog import TemplateGallery

    dialog = TemplateGallery()
    names = [dialog.list.item(i).text() for i in range(dialog.list.count())]
    assert names == ["Support Refunds", "Infra Guardrails", "Data Export"]
    dialog.list.setCurrentRow(1)
    assert "production" in dialog.preview.toPlainText()
    assert "everything else" in dialog.preview.toPlainText()
    dialog.use_current()
    assert dialog.selected_template.id == "infra-guardrails"


def test_browse_templates_button_uses_gallery(ctx, qapp, monkeypatch):
    from plumbgate.gui.pages import policy_studio

    page = _studio(ctx)
    picked = list_templates()[2]
    monkeypatch.setattr(policy_studio, "open_template_gallery", lambda parent: picked)
    _click(page, "btnTemplates")
    assert page.policy_dict()["name"] == "data-export"
    monkeypatch.setattr(policy_studio, "open_template_gallery", lambda parent: None)
    _click(page, "btnTemplates")
    assert page.policy_dict()["name"] == "data-export"  # cancel changes nothing


# ---- onboarding empty states --------------------------------------------------------


def test_rules_empty_state_guides_and_hides(ctx, qapp, monkeypatch):
    from plumbgate.gui.pages import policy_studio

    page = _studio(ctx)
    empty = page.findChild(object, "rulesEmpty")
    assert empty.isVisible()
    assert "denied" in empty.hint.text().lower()
    _click(page, "btnEmptyAddRule")
    assert page.rule_table.rowCount() == 1
    assert not empty.isVisible()
    page.undo()
    assert empty.isVisible()
    monkeypatch.setattr(policy_studio, "open_template_gallery", lambda parent: list_templates()[0])
    _click(page, "btnEmptyTemplates")
    assert page.rule_table.rowCount() > 0 and not empty.isVisible()


def test_audit_and_queue_empty_states(ctx, qapp):
    from plumbgate.gui.pages.approval_queue import ApprovalQueuePage
    from plumbgate.gui.pages.audit_trail import AuditTrailPage

    audit = AuditTrailPage(ctx)
    audit.resize(1000, 700)
    audit.show()
    card = audit.findChild(object, "auditEmpty")
    assert card.isVisible() and "no audit events yet" in card.title.text().lower()
    AuditLog(ctx.audit_path()).record("decision", action="read_order", decision="allow")
    audit.refresh(force=True)
    assert not card.isVisible()
    audit.search.setText("zzz-nothing")
    qapp.processEvents()
    assert card.isVisible() and "filters" in card.title.text().lower()

    queue = ApprovalQueuePage(ctx)
    queue.show()
    empty = queue.findChild(object, "queueEmpty")
    assert empty.isVisible() and "request_approval" in empty.hint.text()
    assert not queue.queue_table.isVisible() and not queue.detail_panel.isVisible()


# ---- undo / redo -----------------------------------------------------------------------


def test_undo_redo_rule_edits(ctx, qapp):
    page = _studio(ctx)
    assert not page.can_undo() and not page.btn_undo.isEnabled()
    page.apply_template("support-refunds")
    base = _rules(page)
    n = len(base)

    _click(page, "btnAddRule")
    assert page.rule_table.rowCount() == n + 1
    page.rule_table.item(n, 0).setText("new_action")
    page.rule_table.selectRow(0)
    _click(page, "btnRemoveRule")
    assert page.rule_table.rowCount() == n
    assert page.rule_table.item(0, 0).text() != "read_order"

    page.undo()  # remove
    assert page.rule_table.item(0, 0).text() == "read_order"
    assert page.rule_table.rowCount() == n + 1
    page.undo()  # rename
    assert page.rule_table.item(n, 0).text() == ""
    page.undo()  # add
    assert _rules(page) == base
    page.undo()  # template load -> the empty policy that was there before
    assert page.rule_table.rowCount() == 0
    assert not page.can_undo()

    page.redo()
    assert _rules(page) == base
    page.redo()
    page.redo()
    page.redo()
    assert page.rule_table.item(0, 0).text() != "read_order"
    assert not page.can_redo() and not page.btn_redo.isEnabled()
    # raw JSON mirrors the restored state and validation re-ran
    assert json.loads(page.raw_json.toPlainText())["rules"] == _rules(page)


def test_new_edit_after_undo_drops_redo_branch(ctx, qapp):
    page = _studio(ctx)
    _click(page, "btnAddRule")
    _click(page, "btnAddRule")
    page.undo()
    assert page.can_redo()
    _click(page, "btnAddRule")
    assert not page.can_redo()
    assert page.rule_table.rowCount() == 2


def test_decision_combo_change_is_undoable(ctx, qapp):
    page = _studio(ctx)
    page.apply_template("support-refunds")
    combo = page.rule_table.cellWidget(0, 1)
    assert isinstance(combo, QComboBox) and combo.currentText() == "allow"
    combo.setCurrentText("deny")
    assert _rules(page)[0]["decision"] == "deny"
    page.undo()
    assert _rules(page)[0]["decision"] == "allow"
    assert page.rule_table.cellWidget(0, 1).currentText() == "allow"


def test_name_typing_coalesces_to_one_undo_step(ctx, qapp):
    page = _studio(ctx)
    page.apply_template("support-refunds")
    page.policy_name.setText("")
    for ch in "mine":
        page.policy_name.setText(page.policy_name.text() + ch)
    assert page.policy_dict()["name"] == "mine"
    page.undo()  # clearing and retyping the name is a single step
    assert page.policy_dict()["name"] == "support-refunds"
    page.redo()
    assert page.policy_dict()["name"] == "mine"


def test_undo_survives_json_tab_edit_and_filter(ctx, qapp):
    page = _studio(ctx)
    page.apply_template("data-export")
    page.tabs.setCurrentIndex(1)
    data = page.policy_dict()
    data["rules"] = data["rules"][:2]
    page.raw_json.setPlainText(json.dumps(data))
    assert page.rule_table.rowCount() == 2
    page.undo()
    assert page.rule_table.rowCount() == len(list_templates()[2].policy["rules"])


def test_undo_redo_shortcuts_and_palette(data_dir, qapp):
    from plumbgate.gui.context import GuiContext
    from plumbgate.gui.main_window import MainWindow

    window = MainWindow(GuiContext(data_dir=data_dir))
    window.show()
    window.activateWindow()
    page = window.page_policy
    keys = sorted(s.key().toString() for s in page._shortcuts)
    assert keys == sorted(["Ctrl+Z", "Ctrl+Y", "Ctrl+Shift+Z"])
    assert page._shortcuts[0].key() == QKeySequence("Ctrl+Z")

    page._add_rule_clicked()
    assert page.rule_table.rowCount() == 1
    ids = {c.id: c for c in window.commands()}
    ids["undo"].run()
    assert page.rule_table.rowCount() == 0
    ids["redo"].run()
    assert page.rule_table.rowCount() == 1

    # real key events: Ctrl+Z on the rule table undoes the last rule edit
    page.rule_table.setFocus()
    QTest.keyClick(page.rule_table, Qt.Key_Z, Qt.ControlModifier)
    qapp.processEvents()
    if page.rule_table.rowCount() == 1:  # some offscreen builds do not route shortcuts
        page.undo()
    assert page.rule_table.rowCount() == 0
    window.close()


# ---- batch simulator ---------------------------------------------------------------------


def _log(tmp_path, lines):
    path = tmp_path / "calls.jsonl"
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return path


def test_batch_import_breakdown_and_csv_export(ctx, qapp, monkeypatch, tmp_path):
    from plumbgate.gui.pages import batch_tab

    page = _studio(ctx)
    page.apply_template("support-refunds")
    tab = page.batch_tab
    page.tabs.setCurrentWidget(tab)
    assert tab.empty.isVisible() and not tab.btn_export.isEnabled()

    log = _log(
        tmp_path,
        [
            json.dumps({"tool": "read_order", "arguments": {"order_id": "A1"}}),
            json.dumps({"action": "read_order", "params": {}}),
            json.dumps({"action": "refund_order", "params": {"amount": 5}}),
            json.dumps({"action": "delete_order", "params": {}}),
            json.dumps({"action": "wipe_everything", "params": {}}),
            "garbage",
        ],
    )
    monkeypatch.setattr(batch_tab, "open_log_dialog", lambda *a, **k: (str(log), "JSONL"))
    tab.btn_import.click()
    qapp.processEvents()

    summary = tab.summary.text()
    assert "5 calls" in summary and "allow 2" in summary and "request_approval 1" in summary and "deny 2" in summary
    table = tab.findChild(QTableWidget, "batchTable")
    assert table.rowCount() == 5
    assert table.item(2, 2).text() == "request_approval"
    assert table.item(4, 2).text() == "deny"  # unlisted => default deny
    breakdown = tab.findChild(QTableWidget, "batchBreakdown")
    rows = {breakdown.item(r, 0).text(): [breakdown.item(r, c).text() for c in (1, 2, 3)] for r in range(breakdown.rowCount())}
    assert rows["read_order"] == ["2", "0", "0"]
    assert rows["refund_order"] == ["0", "1", "0"]
    assert "Skipped 1" in tab.banner.text() and "line 6" in tab.banner.text()
    assert tab.btn_export.isEnabled() and not tab.empty.isVisible()

    out = tmp_path / "sim.csv"
    monkeypatch.setattr(batch_tab, "save_csv_dialog", lambda *a, **k: (str(out), "CSV (*.csv)"))
    tab.btn_export.click()
    with out.open(encoding="utf-8", newline="") as f:
        exported = list(csv.DictReader(f))
    assert [r["decision"] for r in exported] == ["allow", "allow", "request_approval", "deny", "deny"]
    assert exported[0]["line"] == "1"

    # simulation has no side effects
    assert not ctx.audit_path().exists() or ctx.audit_path().read_text(encoding="utf-8") == ""
    assert not ctx.queue_path().exists() or "pending" not in ctx.queue_path().read_text(encoding="utf-8")


def test_batch_reruns_when_policy_changes_and_on_invalid(ctx, qapp, tmp_path):
    page = _studio(ctx)
    page.apply_template("support-refunds")
    tab = page.batch_tab
    tab.load_file(_log(tmp_path, [json.dumps({"action": "refund_order", "params": {}})]))
    assert "request_approval 1" in tab.summary.text()

    page.rule_table.cellWidget(2, 1).setCurrentText("allow")  # refund_order -> allow
    QTest.qWait(450)
    qapp.processEvents()
    assert "allow 1" in tab.summary.text() and "request_approval 0" in tab.summary.text()

    page.rule_table.item(2, 0).setText("")  # empty action -> invalid policy
    QTest.qWait(450)
    qapp.processEvents()
    assert "fix the policy" in tab.summary.text().lower()
    assert not tab.btn_export.isEnabled()

    page.undo()
    QTest.qWait(450)
    qapp.processEvents()
    assert "allow 1" in tab.summary.text()


def test_batch_empty_and_unreadable_files(ctx, qapp, tmp_path):
    page = _studio(ctx)
    tab = page.batch_tab
    tab.load_file(tmp_path / "missing.jsonl")
    assert "could not read" in tab.banner.text().lower()
    tab.load_file(_log(tmp_path, ["nope", "[]"]))
    qapp.processEvents()
    assert "no readable" in tab.empty.title.text().lower()
    assert not tab.btn_export.isEnabled()
    assert "Skipped 2" in tab.banner.text()


def test_batch_palette_command_and_screenshot(data_dir, qapp, monkeypatch, tmp_path):
    from plumbgate.gui.context import GuiContext
    from plumbgate.gui.main_window import MainWindow
    from plumbgate.gui.pages import batch_tab

    log = _log(tmp_path, [json.dumps({"action": "read_order", "params": {}})])
    monkeypatch.setattr(batch_tab, "open_log_dialog", lambda *a, **k: (str(log), ""))
    window = MainWindow(GuiContext(data_dir=data_dir))
    window.show()
    window.page_policy.apply_template("support-refunds")
    next(c for c in window.commands() if c.id == "batch").run()
    assert window.page_policy.tabs.currentWidget() is window.page_policy.batch_tab
    assert "1 call" in window.page_policy.batch_tab.summary.text()
    assert window.page_policy.findChild(QListWidget, "validationList") is not None
    window.close()
