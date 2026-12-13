"""Policy Studio: rules, validation, simulator, and the test runner."""
from __future__ import annotations

import json
from pathlib import Path

from PySide6.QtWidgets import (
    QComboBox,
    QLabel,
    QLineEdit,
    QListWidget,
    QPlainTextEdit,
    QPushButton,
    QTableWidget,
)


def _page(ctx):
    from plumbgate.gui.pages.policy_studio import PolicyStudioPage

    page = PolicyStudioPage(ctx)
    page.resize(1200, 760)
    page.show()
    return page


def _issues(page) -> list[str]:
    listing = page.findChild(QListWidget, "validationList")
    return [listing.item(i).text() for i in range(listing.count())]


def test_window_page_constructs(ctx, qapp):
    page = _page(ctx)
    assert page.objectName() == "pagePolicyStudio"
    assert page.findChild(QLabel, "defaultRow").text().startswith("default: deny")
    qapp.processEvents()


def test_rule_builder_edits_round_trip_to_valid_dict(ctx, qapp):
    page = _page(ctx)
    page.findChild(QLineEdit, "policyName").setText("studio")
    page.findChild(QPushButton, "btnAddRule").click()
    table = page.findChild(QTableWidget, "ruleTable")
    table.item(0, 0).setText("read_order")
    table.cellWidget(0, 1).setCurrentText("allow")
    table.item(0, 2).setText("reads are fine")
    qapp.processEvents()
    payload = json.loads(page.findChild(QPlainTextEdit, "rawJson").toPlainText())
    assert payload["name"] == "studio"
    assert payload["default"] == "deny"
    assert payload["rules"][0]["action"] == "read_order"
    assert payload["rules"][0]["decision"] == "allow"
    assert payload["rules"][0]["reason"] == "reads are fine"
    assert _issues(page) == ["No issues."]


def test_invalid_policy_shows_issue_and_bad_json_does_not_crash(ctx, qapp):
    page = _page(ctx)
    page.findChild(QLineEdit, "policyName").setText("")
    qapp.processEvents()
    assert any("name" in text for text in _issues(page))
    page.findChild(QPlainTextEdit, "rawJson").setPlainText("{")
    qapp.processEvents()
    assert any("Invalid JSON" in text for text in _issues(page))
    assert page.policy_dict()["default"] == "deny"


def test_simulator_default_denies_unlisted_action(ctx, qapp):
    page = _page(ctx)
    page.findChild(QLineEdit, "simAction").setText("nuke")
    page.findChild(QPlainTextEdit, "simParams").setPlainText("{}")
    page.findChild(QPushButton, "btnSimulate").click()
    assert page.findChild(QLabel, "simDecision").text() == "deny"
    assert "default" in page.findChild(QLabel, "simRule").text()


def test_runner_shows_pass_and_fail_rows(ctx, qapp):
    page = _page(ctx)
    page.findChild(QLineEdit, "policyName").setText("studio")
    page.findChild(QPushButton, "btnAddRule").click()
    rules = page.findChild(QTableWidget, "ruleTable")
    rules.item(0, 0).setText("read_order")
    rules.cellWidget(0, 1).setCurrentText("allow")

    page.findChild(QPushButton, "btnAddCase").click()
    page.findChild(QPushButton, "btnAddCase").click()
    cases = page.findChild(QTableWidget, "caseTable")
    cases.item(0, 0).setText("read_order")
    cases.cellWidget(0, 2).setCurrentText("allow")
    cases.item(1, 0).setText("delete_order")
    cases.cellWidget(1, 2).setCurrentText("allow")
    page.findChild(QPushButton, "btnRunCases").click()
    qapp.processEvents()

    assert cases.item(0, 3).text() == "PASS"
    assert cases.item(1, 3).text() == "FAIL"
    assert cases.item(0, 3).background().color().green() > cases.item(0, 3).background().color().red()
    assert cases.item(1, 3).background().color().red() > cases.item(1, 3).background().color().green()
    summary = page.findChild(QLabel, "caseSummary").text()
    assert "1 passed" in summary
    assert "1 failed" in summary


def test_save_and_import_cases_round_trip(ctx, qapp, monkeypatch, tmp_path):
    page = _page(ctx)
    page.findChild(QLineEdit, "policyName").setText("refunds")
    page.findChild(QPushButton, "btnAddRule").click()
    rules = page.findChild(QTableWidget, "ruleTable")
    rules.item(0, 0).setText("read_order")
    rules.cellWidget(0, 1).setCurrentText("allow")
    dest = ctx.policies_dir() / "refunds.json"
    monkeypatch.setattr(
        "plumbgate.gui.pages.policy_studio.save_file_dialog",
        lambda *args, **kwargs: (str(dest), "JSON (*.json)"),
    )
    assert page.save() is True
    saved = json.loads(dest.read_text(encoding="utf-8"))
    assert saved["default"] == "deny"
    assert saved["rules"][0]["action"] == "read_order"

    cases_path = tmp_path / "refunds.tests.json"
    cases_path.write_text(
        json.dumps(
            {
                "policy": "refunds.json",
                "cases": [
                    {"action": "read_order", "expect": "allow"},
                    {"action": "nuke", "expect": "deny"},
                ],
            }
        ),
        encoding="utf-8",
    )
    monkeypatch.setattr(
        "plumbgate.gui.pages.policy_studio.open_file_dialog",
        lambda *args, **kwargs: (str(cases_path), "JSON (*.json)"),
    )
    page.import_cases()
    table = page.findChild(QTableWidget, "caseTable")
    assert table.rowCount() == 2
    assert table.item(1, 0).text() == "nuke"
    export_path = tmp_path / "out.tests.json"
    monkeypatch.setattr(
        "plumbgate.gui.pages.policy_studio.save_file_dialog",
        lambda *args, **kwargs: (str(export_path), "JSON (*.json)"),
    )
    page.export_cases()
    exported = json.loads(Path(export_path).read_text(encoding="utf-8"))
    assert exported["policy"] == "refunds.json"
    assert exported["cases"][0]["expect"] == "allow"
    assert isinstance(page.findChild(QComboBox, "policyPicker"), QComboBox)


def test_rule_reason_is_not_cut_off(ctx, qapp):
    # The Reason column kept its 100 px default ("refunds need ...") while Match took the rest.
    path = ctx.policies_dir() / "p.json"
    path.write_text(json.dumps({"name": "p", "default": "deny", "rules": [
        {"action": "refund_order", "decision": "request_approval", "reason": "refunds need review"}]}))
    page = _page(ctx)
    page.load_path(path)
    qapp.processEvents()
    table = page.findChild(QTableWidget, "ruleTable")
    item = table.item(0, 2)
    needed = table.fontMetrics().horizontalAdvance(item.text()) + 12
    assert table.columnWidth(2) >= needed
