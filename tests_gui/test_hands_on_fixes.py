"""Fixes from the hands-on test of 1.3.0 on Windows (templates, simulator, banner, test call, guide, title)."""
from __future__ import annotations

import json

from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QLabel, QLineEdit, QPlainTextEdit, QPushButton, QTableWidget, QWidget

import plumbgate
from plumbgate.approvals import ApprovalQueue
from plumbgate.gui.context import GuiContext


def _studio(ctx):
    from plumbgate.gui.pages.policy_studio import PolicyStudioPage

    page = PolicyStudioPage(ctx)
    page.resize(1200, 760)
    page.show()
    return page


def _queue(ctx):
    from plumbgate.gui.pages.approval_queue import ApprovalQueuePage

    page = ApprovalQueuePage(ctx)
    page.resize(1100, 720)
    page.show()
    return page


def _audit_events(ctx) -> list[dict]:
    path = ctx.audit_path()
    if not path.exists():
        return []
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def test_use_template_closes_the_gallery_even_after_a_double_click(ctx, qapp, monkeypatch):
    from plumbgate.gui import templates_dialog

    page = _studio(ctx)
    opened = []
    original = templates_dialog.TemplateGallery.__init__

    def counting(self, *args, **kwargs):
        original(self, *args, **kwargs)
        opened.append(self)

    monkeypatch.setattr(templates_dialog.TemplateGallery, "__init__", counting)

    def use_open_gallery():
        for dialog in opened:
            if dialog.isVisible():
                dialog.btn_use.click()

    # Two clicks queued together: the second used to open a new gallery after "Use template".
    QTimer.singleShot(0, page.btn_templates.click)
    QTimer.singleShot(0, page.btn_templates.click)
    for delay in (150, 300, 450):
        QTimer.singleShot(delay, use_open_gallery)
    deadline = QTimer()
    deadline.setSingleShot(True)
    deadline.start(700)
    while deadline.isActive():
        qapp.processEvents()
    assert len(opened) == 1
    assert not opened[0].isVisible()
    assert page.findChild(QTableWidget, "ruleTable").rowCount() > 0


def test_simulator_names_the_matched_rule_1_based(ctx, qapp):
    page = _studio(ctx)
    page.apply_template("support-refunds")
    rules = page.policy_dict()["rules"]
    row = next(i for i, rule in enumerate(rules) if rule["action"] == "refund_order")
    page.findChild(QLineEdit, "simAction").setText("refund_order")
    page.findChild(QPlainTextEdit, "simParams").setPlainText('{"order_id": "A-1001", "amount": 40}')
    page.findChild(QPushButton, "btnSimulate").click()
    assert page.findChild(QLabel, "simRule").text() == f"rule {row + 1} (refund_order)"


def test_toolbar_does_not_move_when_the_banner_clears(ctx, qapp):
    page = _studio(ctx)
    save = page.findChild(QPushButton, "btnSave")
    qapp.processEvents()
    before = save.mapTo(page, save.rect().topLeft())
    page.apply_template("support-refunds")  # shows "Loaded the ... template" in the banner
    qapp.processEvents()
    shown = save.mapTo(page, save.rect().topLeft())
    page.banner.clear_message()
    qapp.processEvents()
    after = save.mapTo(page, save.rect().topLeft())
    assert before == shown == after


def test_studio_test_call_goes_through_the_real_gate(ctx, qapp):
    page = _studio(ctx)
    page.apply_template("support-refunds")
    page.findChild(QLineEdit, "simAction").setText("refund_order")
    page.findChild(QPlainTextEdit, "simParams").setPlainText('{"order_id": "A-1001", "amount": 40}')
    page.findChild(QPushButton, "btnSendTestCall").click()

    pending = ApprovalQueue(ctx.queue_path()).list("pending")
    assert len(pending) == 1
    assert pending[0].action == "refund_order"
    assert pending[0].params == {"order_id": "A-1001", "amount": 40, "test_call": True}
    events = [e["event"] for e in _audit_events(ctx)]
    assert events == ["decision", "approval_requested"]
    assert pending[0].id in page.banner.text()


def test_studio_test_call_that_is_denied_is_audited_as_blocked(ctx, qapp):
    page = _studio(ctx)
    page.apply_template("support-refunds")
    page.findChild(QLineEdit, "simAction").setText("delete_order")
    page.findChild(QPushButton, "btnSendTestCall").click()
    assert ApprovalQueue(ctx.queue_path()).list() == []
    assert [e["event"] for e in _audit_events(ctx)] == ["decision", "blocked"]
    assert "denied" in page.banner.text()


def test_empty_queue_can_send_a_test_call_and_review_it(ctx, qapp):
    page = _queue(ctx)
    empty = page.findChild(QWidget, "queueEmpty")
    assert empty.isVisible()
    empty.findChild(QPushButton, "btnSendTestCall").click()
    qapp.processEvents()

    table = page.findChild(QTableWidget, "queueTable")
    assert table.rowCount() == 1
    assert not empty.isVisible()
    assert table.item(0, 1).text() == "refund_order"
    page.findChild(QLineEdit, "reviewerName").setText("ada")
    page.findChild(QPushButton, "btnApprove").click()
    qapp.processEvents()
    (request,) = ApprovalQueue(ctx.queue_path()).list()
    assert request.status == "approved"
    assert request.params["test_call"] is True
    events = [e["event"] for e in _audit_events(ctx)]
    assert events[:2] == ["decision", "approval_requested"]
    assert events[-1] == "approval_approved"


def test_footer_guide_button_opens_the_guide_and_first_run_opens_it_once(data_dir, qapp):
    from plumbgate.gui.main_window import MainWindow

    ctx = GuiContext(data_dir=data_dir)
    window = MainWindow(ctx)
    window.show()
    assert window.windowTitle() == f"PlumbGate {plumbgate.__version__}"

    first = window.open_guide_on_first_run()
    assert first is not None and first.isVisible()
    assert window.open_guide_on_first_run() is None
    assert GuiContext(data_dir=data_dir).guide_shown()  # remembered in settings.json

    first.close()
    window.findChild(QPushButton, "statusGuideBtn").click()
    assert window.guide is not None and window.guide.isVisible()
    window.close()


def test_a_long_banner_message_stays_one_line_and_keeps_the_toolbar_still(ctx, qapp):
    page = _studio(ctx)
    page.resize(1000, 760)
    save = page.findChild(QPushButton, "btnSave")
    qapp.processEvents()
    before = save.mapTo(page, save.rect().topLeft())
    height = page.banner.height()
    message = ("Test call sent through the gate and held for approval: it is waiting in the Approval "
               "Queue (request 0123456789abcdef0123456789abcdef). " * 3)
    page.banner.show_info(message)
    qapp.processEvents()
    assert save.mapTo(page, save.rect().topLeft()) == before
    assert page.banner.height() == height
    assert page.banner.text() == message  # the full message, also in the tooltip
    assert page.banner.toolTip() == message
    shown = super(type(page.banner), page.banner).text()
    assert shown.endswith("…") and len(shown) < len(message)


def test_a_simulator_result_does_not_move_its_buttons(ctx, qapp):
    page = _studio(ctx)
    page.resize(1000, 760)
    page.apply_template("support-refunds")
    button = page.findChild(QPushButton, "btnSendTestCall")
    qapp.processEvents()
    before = button.mapTo(page, button.rect().topLeft()), button.width()
    page.findChild(QLineEdit, "simAction").setText("refund_order")
    page.findChild(QPlainTextEdit, "simParams").setPlainText('{"order_id": "A-1001", "amount": 40}')
    page.findChild(QPushButton, "btnSimulate").click()
    qapp.processEvents()
    assert page.findChild(QLabel, "simRule").text().startswith("rule ")
    assert (button.mapTo(page, button.rect().topLeft()), button.width()) == before
