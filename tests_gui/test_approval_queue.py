"""Approval queue: list, approve, reject, reviewer required, high-risk confirm."""
from __future__ import annotations

from PySide6.QtWidgets import QLabel, QLineEdit, QMessageBox, QPushButton, QTableWidget, QWidget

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
    assert page.findChild(QWidget, "queueEmpty").isVisible() is False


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

    monkeypatch.setattr("plumbgate.gui.pages.approval_queue.confirm_question", _question)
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
    assert page.findChild(QWidget, "queueEmpty").isVisible()


def test_reviewer_is_remembered(ctx, qapp):
    _submit(ctx, "read_order", {"order_id": "4"})
    page = _page(ctx)
    page.findChild(QLineEdit, "reviewerName").setText("grace")
    again = _page(ctx)
    assert again.findChild(QLineEdit, "reviewerName").text() == "grace"


def test_agent_text_is_shown_as_plain_text_never_rich_text(ctx, qapp):
    # PG-06: HTML in a parameter must not be rendered in the reviewer's decision screen.
    from PySide6.QtCore import Qt

    from plumbgate.gui.widgets.risk_badge import RiskBadge

    _submit(ctx, "<b>lookup</b>", {"scope": '<b style="color:red">APPROVED BY SECURITY</b>*'})
    page = _page(ctx)
    for name in ("detailAction", "riskReasons", "detailReviewer", "detailStatus", "banner"):
        assert page.findChild(QLabel, name).textFormat() == Qt.PlainText, name
    assert "APPROVED BY SECURITY" in page.findChild(QLabel, "riskReasons").text()
    badge = page.findChild(RiskBadge, "detailRisk")
    assert badge.textFormat() == Qt.PlainText
    assert "&lt;b style=" in badge.toolTip()  # escaped, so the tooltip shows the markup literally


def test_risk_cell_has_no_text_under_the_chip_but_keeps_an_accessible_level(ctx, qapp):
    # PG-19 / PG-28
    from PySide6.QtCore import Qt

    _submit(ctx, "delete_order", {"order_id": "1"})
    page = _page(ctx)
    item = page.findChild(QTableWidget, "queueTable").item(0, 4)
    assert item.text() == ""
    assert item.data(Qt.AccessibleTextRole) in ("low", "medium", "high")
    assert page.findChild(QLineEdit, "reviewerName").accessibleName() == "Reviewer name"


def test_decided_request_leaves_no_other_row_highlighted(ctx, qapp):
    # Approving under the Pending filter used to highlight the next request while the detail pane
    # still showed the approved one.
    first = _submit(ctx, "read_order", {"order_id": "1"})
    _submit(ctx, "read_order", {"order_id": "2"})
    page = _page(ctx)
    table = page.findChild(QTableWidget, "queueTable")
    table.selectRow(page._ids.index(first.id))
    page.findChild(QLineEdit, "reviewerName").setText("ada")
    page.findChild(QPushButton, "btnApprove").click()
    qapp.processEvents()
    assert page.findChild(QLineEdit, "detailId").text() == first.id
    assert table.selectedItems() == []


def test_disabled_decision_buttons_look_disabled(ctx, qapp):
    from plumbgate.gui.theme import apply_theme

    for mode in ("dark", "light"):
        apply_theme(qapp, mode)
        _submit(ctx, "read_order", {"order_id": str(len(mode))})
        page = _page(ctx)
        approve = page.findChild(QPushButton, "btnApprove")
        reviewer = page.findChild(QLineEdit, "reviewerName")
        reviewer.setText("ada")
        qapp.processEvents()
        assert approve.isEnabled()
        enabled = approve.grab().toImage().pixelColor(4, approve.height() // 2)
        reviewer.setText("")
        qapp.processEvents()
        assert not approve.isEnabled()
        disabled = approve.grab().toImage().pixelColor(4, approve.height() // 2)
        assert enabled != disabled, mode
        page.close()
    qapp.setStyleSheet("")


def test_review_saved_but_not_audited_shows_the_saved_status(ctx, qapp, monkeypatch):
    class BrokenAudit:
        def record(self, *args, **kwargs):
            raise OSError("audit log is locked")

    request = _submit(ctx, "read_order", {"order_id": "7"})
    page = _page(ctx)
    monkeypatch.setattr(ctx, "make_audit", lambda: BrokenAudit())
    page.findChild(QLineEdit, "reviewerName").setText("ada")
    page.findChild(QPushButton, "btnApprove").click()
    qapp.processEvents()
    assert ApprovalQueue(ctx.queue_path()).get(request.id).status == "approved"
    assert page.findChild(QLabel, "detailStatus").text() == "approved"
    assert "NOT written" in page.banner.text()
