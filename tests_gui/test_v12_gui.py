"""1.2 GUI additions: cancel/revoke, parameter-constraint round trip, audit integrity."""
from __future__ import annotations

import json

from PySide6.QtWidgets import QGroupBox, QLabel, QLineEdit, QPushButton, QTableWidget

from plumbgate import ApprovalError, ApprovalQueue, AuditLog, Policy


def test_cancel_revokes_an_approved_request(ctx, qapp):
    from plumbgate.gui.pages.approval_queue import ApprovalQueuePage

    queue = ApprovalQueue(ctx.queue_path())
    request = queue.submit("refund_order", {"order_id": "A-1001", "amount": 40}, "support")
    queue.approve(request.id, "ada")
    page = ApprovalQueuePage(ctx)
    page.status_filter.setCurrentText("Approved")
    page.show()
    page.findChild(QLineEdit, "reviewerName").setText("ada")
    assert not page.findChild(QPushButton, "btnApprove").isEnabled()
    assert "Expires" in page.findChild(QLabel, "detailStatus").toolTip()
    cancel = page.findChild(QPushButton, "btnCancel")
    assert cancel.isEnabled()
    cancel.click()
    qapp.processEvents()

    assert queue.get(request.id).status == "cancelled"
    assert not cancel.isEnabled()
    events = AuditLog(ctx.audit_path()).query(events="approval_cancelled")
    assert events and events[0]["request_id"] == request.id
    try:
        queue.consume(request.id, "refund_order", {"order_id": "A-1001", "amount": 40})
        raise AssertionError("a revoked approval was consumed")
    except ApprovalError:
        pass


def test_rule_table_keeps_parameter_constraints(ctx, qapp):
    from plumbgate.gui.pages.policy_studio import PolicyStudioPage

    constraints = {"amount": {"type": "number", "max": 500}}
    path = ctx.policies_dir() / "limits.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({"name": "limits", "default": "deny", "rules": [
        {"action": "refund_order", "decision": "request_approval", "params": constraints},
        {"action": "read_order", "decision": "allow"},
    ]}), encoding="utf-8")
    page = PolicyStudioPage(ctx)
    page.show()
    page.load_path(path)
    table = page.findChild(QTableWidget, "ruleTable")
    table.item(0, 2).setText("refunds need review")  # edit through the table, then save
    table.selectRow(0)
    page.findChild(QPushButton, "btnDown").click()
    qapp.processEvents()
    assert page.save()

    saved = Policy.load(path)
    assert [r["action"] for r in saved.rules] == ["read_order", "refund_order"]
    assert saved.rules[1]["params"] == constraints
    assert saved.rules[1]["reason"] == "refunds need review"
    assert saved.evaluate("refund_order", {"amount": 9000}).decision == "deny"
    assert any(
        "dry run" in box.title() for box in page.findChildren(QGroupBox)
    )


def test_settings_reports_audit_integrity(ctx, qapp):
    from plumbgate.gui.pages.settings_page import SettingsPage

    audit = AuditLog(ctx.audit_path())
    audit.record("decision", action="read_order", decision="allow")
    audit.record("executed", action="read_order", outcome="success")
    page = SettingsPage(ctx)
    label = page.findChild(QLabel, "auditIntegrity")
    assert "intact: 2 entries" in label.text()

    text = ctx.audit_path().read_text(encoding="utf-8").replace('"allow"', '"deny"')
    ctx.audit_path().write_text(text, encoding="utf-8")
    page.findChild(QPushButton, "verifyAuditBtn").click()
    assert "FAILED" in label.text() and "line 1" in label.text()

    ctx.audit_path().write_text(json.dumps({"ts": "2025-01-01T00:00:00Z", "event": "decision"}) + chr(10), encoding="utf-8")
    audit.record("decision", action="read_order", decision="allow")
    page.verify_audit()
    assert label.text().startswith("PARTLY UNVERIFIED: 1 entries")
