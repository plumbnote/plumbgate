"""Approval queue: list, approve, reject, reviewer required, high-risk confirm."""
from __future__ import annotations

from PySide6.QtWidgets import QLabel, QLineEdit, QMessageBox, QPushButton, QTableWidget

from plumbgate.approvals import ApprovalQueue
from plumbgate.audit import AuditLog


def _page(ctx):
    from plumbgate.gui.pages.approval_queue import ApprovalQueuePage

    page = ApprovalQueuePage(ctx)
    page.resize(1100, 720)
    page.show()
    return page


def _submit(ctx, action, params):
    return ApprovalQueue(ctx.queue_path()).submit(action, params, "support")


def test_lists_pending_request(ctx, qapp):
    request = _submit(ctx, "read_order", {"order_id": "1"})
    page = _page(ctx)
    table = page.findChild(QTableWidget, "queueTable")
    assert table.rowCount() == 1
    assert table.item(0, 1).text() == "read_order"
    assert page.findChild(QLineEdit, "detailId").text() == request.id
    assert page.findChild(QLabel, "emptyState").isVisible() is False


def test_approve_records_reviewer_and_audit_event(ctx, qapp):
    request = _submit(ctx, "read_order", {"order_id": "1"})
    page = _page(ctx)
    page.findChild(QLineEdit, "reviewerName").setText("ada")
    page.findChild(QPushButton, "btnApprove").click()
    qapp.processEvents()
    stored = ApprovalQueue(ctx.queue_path()).get(request.id)
    assert stored.status == "approved"
    assert stored.reviewer == "ada"
    assert page.findChild(QLabel, "detailStatus").text() == "approved"
    assert page.findChild(QLabel, "detailReviewer").text() == "ada"
    assert page.findChild(QLabel, "detailReviewedAt").text() not in {"", "—"}
    events = AuditLog(ctx.audit_path()).query(events="approval_approved")
    assert events and events[0]["reviewer"] == "ada"
    assert events[0]["request_id"] == request.id


def test_reject_path(ctx, qapp):
    request = _submit(ctx, "read_order", {"order_id": "9"})
    page = _page(ctx)
    page.findChild(QLineEdit, "reviewerName").setText("ada")
    page.findChild(QPushButton, "btnReject").click()
    stored = ApprovalQueue(ctx.queue_path()).get(request.id)
    assert stored.status == "rejected"
    assert stored.reviewer == "ada"
    events = AuditLog(ctx.audit_path()).query(events="approval_rejected")
    assert events and events[0]["reviewer"] == "ada"


def test_reviewer_required(ctx, qapp):
    _submit(ctx, "read_order", {"order_id": "3"})
    page = _page(ctx)
    name = page.findChild(QLineEdit, "reviewerName")
    name.setText("")
    qapp.processEvents()
    assert page.findChild(QPushButton, "btnApprove").isEnabled() is False
    assert page.findChild(QPushButton, "btnReject").isEnabled() is False
    page.findChild(QPushButton, "btnApprove").click()
    assert ApprovalQueue(ctx.queue_path()).list("pending")


def test_high_risk_confirm_gates_approve(ctx, qapp, monkeypatch):
    request = _submit(ctx, "delete_database", {"target": "prod"})
    page = _page(ctx)
    page.findChild(QLineEdit, "reviewerName").setText("ada")
    answers = {"value": QMessageBox.StandardButton.No}

    def _question(*_args, **_kwargs):
        return answers["value"]

    monkeypatch.setattr("plumbgate.gui.pages.approval_queue.QMessageBox.question", _question)
    page.findChild(QPushButton, "btnApprove").click()
    assert ApprovalQueue(ctx.queue_path()).get(request.id).status == "pending"
    answers["value"] = QMessageBox.StandardButton.Yes
    page.findChild(QPushButton, "btnApprove").click()
    assert ApprovalQueue(ctx.queue_path()).get(request.id).status == "approved"


def test_corrupt_queue_does_not_crash(ctx, qapp):
    ctx.queue_path().write_text("{not-json", encoding="utf-8")
    page = _page(ctx)
    banner = page.findChild(QLabel, "banner")
    assert banner.isVisible()
    assert "corrupt" in banner.text().lower()
    assert page.findChild(QLabel, "emptyState").isVisible()


def test_reviewer_is_remembered(ctx, qapp):
    _submit(ctx, "read_order", {"order_id": "4"})
    page = _page(ctx)
    page.findChild(QLineEdit, "reviewerName").setText("grace")
    again = _page(ctx)
    assert again.findChild(QLineEdit, "reviewerName").text() == "grace"
