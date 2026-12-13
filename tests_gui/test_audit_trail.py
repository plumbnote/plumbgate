"""Audit trail filters and export of the filtered view."""
from __future__ import annotations

import json

from PySide6.QtWidgets import QLabel, QLineEdit, QTableWidget

from plumbgate.audit import AuditLog
from plumbgate.providers import ProviderInfo


def _page(ctx):
    from plumbgate.gui.pages.audit_trail import AuditTrailPage

    page = AuditTrailPage(ctx)
    page.resize(1100, 720)
    page.show()
    return page


def _seed(ctx):
    audit = AuditLog(ctx.audit_path())
    audit.record("decision", action="read_order", decision="allow", policy="support", reason="ok")
    audit.record(
        "approval_approved",
        action="refund_order",
        decision="request_approval",
        policy="support",
        request_id="abc",
        reviewer="ada",
        reason="checked",
    )
    return audit


def test_search_and_event_filter(ctx, qapp):
    from PySide6.QtWidgets import QComboBox, QPlainTextEdit

    _seed(ctx)
    page = _page(ctx)
    table = page.findChild(QTableWidget, "auditTable")
    assert table.rowCount() == 2
    page.findChild(QLineEdit, "auditSearch").setText("refund_order")
    qapp.processEvents()
    assert table.rowCount() == 1
    assert table.item(0, 1).text() == "approval_approved"
    text = page.findChild(QPlainTextEdit, "auditDetail").toPlainText()
    assert "refund_order" in text
    page.findChild(QLineEdit, "auditSearch").setText("")
    page.findChild(QComboBox, "eventFilter").setCurrentText("decision")
    qapp.processEvents()
    assert table.rowCount() == 1
    assert table.item(0, 1).text() == "decision"


def test_export_csv_and_json(ctx, qapp, monkeypatch, tmp_path):
    _seed(ctx)
    page = _page(ctx)
    page.findChild(QLineEdit, "auditSearch").setText("ada")
    qapp.processEvents()
    csv_path = tmp_path / "view.csv"
    json_path = tmp_path / "view.json"

    def _save_csv(*_args, **_kwargs):
        return (str(csv_path), "CSV (*.csv)")

    monkeypatch.setattr("plumbgate.gui.pages.audit_trail.save_file_dialog", _save_csv)
    from PySide6.QtWidgets import QPushButton

    page.findChild(QPushButton, "btnExport").click()
    csv_text = csv_path.read_text(encoding="utf-8")
    assert "ts,event" in csv_text.splitlines()[0]
    assert "refund_order" in csv_text
    assert "read_order" not in csv_text

    def _save_json(*_args, **_kwargs):
        return (str(json_path), "JSON (*.json)")

    monkeypatch.setattr("plumbgate.gui.pages.audit_trail.save_file_dialog", _save_json)
    page.findChild(QPushButton, "btnExport").click()
    payload = json.loads(json_path.read_text(encoding="utf-8"))
    assert len(payload) == 1
    assert payload[0]["reviewer"] == "ada"


def test_corrupt_audit_does_not_crash(ctx, qapp):
    path = ctx.audit_path()
    path.write_text('{"event":"decision","action":"read_order","ts":"2026-01-01T00:00:00Z"}\n{bad\n', encoding="utf-8")
    page = _page(ctx)
    banner = page.findChild(QLabel, "banner")
    assert banner.isVisible()
    assert "malformed" in banner.text().lower()
    assert page.findChild(QTableWidget, "auditTable").rowCount() == 1


def test_missing_audit_shows_info_banner(ctx, qapp):
    page = _page(ctx)
    banner = page.findChild(QLabel, "banner")
    assert banner.isVisible()
    assert "no audit log" in banner.text().lower()


def test_providers_strip_names_and_models_only(ctx, qapp, monkeypatch):
    info = ProviderInfo(
        id="openai",
        name="OpenAI",
        type="openai",
        enabled=True,
        default_model="gpt-test",
        base_url="https://example.invalid",
    )
    monkeypatch.setattr("plumbgate.providers.load_provider_metadata", lambda path=None: [info])
    page = _page(ctx)
    text = page.findChild(QLabel, "providersStrip").text()
    assert "OpenAI" in text
    assert "gpt-test" in text
    assert "api_key" not in text
    assert "example.invalid" not in text


def test_date_filter_covers_whole_local_days():
    # PG-27: bounds are the user's local midnights, converted to UTC, with no lost last second.
    from datetime import date, datetime, timedelta

    from plumbgate.gui.pages.audit_trail import local_day_bounds

    since, until = local_day_bounds(date(2026, 12, 8), date(2026, 12, 8))
    local = datetime(2026, 12, 8).astimezone()
    assert since == local
    assert until == local + timedelta(days=1) - timedelta(microseconds=1)
    assert since.utcoffset() == local.utcoffset()


def test_filter_checkbox_and_last_header_are_readable(ctx, qapp):
    from PySide6.QtCore import Qt
    from PySide6.QtWidgets import QCheckBox

    from plumbgate.gui.theme import apply_theme

    apply_theme(qapp, "dark")
    page = _page(ctx)
    box = page.findChild(QCheckBox, "filterDates")
    qapp.processEvents()
    image = box.grab().toImage()
    # "Date range" used to be drawn in the default dark palette text colour on the dark theme.
    brightest = max(image.pixelColor(x, y).lightness() for x in range(image.width()) for y in range(image.height()))
    assert brightest > 170
    header = page.findChild(QTableWidget, "auditTable").horizontalHeader()
    assert header.defaultAlignment() & Qt.AlignLeft
    qapp.setStyleSheet("")


def test_times_are_shown_in_local_time_like_the_date_filter():
    from datetime import datetime, timezone

    from plumbgate.gui.pages.audit_trail import _short_ts

    local = datetime(2026, 1, 1, 23, 30, tzinfo=timezone.utc).astimezone().strftime("%Y-%m-%d %H:%M")
    assert _short_ts("2026-01-01T23:30:00Z") == local
    assert _short_ts("2026-01-01T23:30:00") == local  # no offset: audit times are UTC
    assert _short_ts("not a time") == "not a time"
