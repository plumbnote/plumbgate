"""Main window navigation, shortcuts, badge, corrupt data, and screenshots."""
from __future__ import annotations

import json

from PySide6.QtWidgets import QLabel, QLineEdit, QPushButton, QWidget

from plumbgate import __version__
from plumbgate.approvals import ApprovalQueue
from plumbgate.audit import AuditLog
from tests_gui.conftest import grab


def _seed(ctx):
    policy = {
        "name": "support-refunds",
        "default": "deny",
        "rules": [
            {"action": "read_order", "decision": "allow"},
            {"action": "refund_order", "decision": "request_approval", "reason": "refunds need review"},
            {"action": "delete_order", "decision": "deny", "reason": "destructive"},
        ],
    }
    path = ctx.policies_dir() / "support-refunds.json"
    path.write_text(json.dumps(policy, indent=2) + "\n", encoding="utf-8")
    queue = ApprovalQueue(ctx.queue_path())
    queue.submit("refund_order", {"order_id": "1001", "amount": 2500}, "support-refunds", "agent")
    queue.submit("read_order", {"order_id": "1002"}, "support-refunds", "agent")
    approved = queue.submit("read_order", {"order_id": "1003"}, "support-refunds", "agent")
    queue.approve(approved.id, "ada", "ok")
    audit = AuditLog(ctx.audit_path())
    audit.record("decision", action="read_order", decision="allow", policy="support-refunds", reason="matched rule")
    audit.record(
        "approval_requested",
        action="refund_order",
        decision="request_approval",
        policy="support-refunds",
        request_id="req-1001",
        reason="refunds need review",
    )
    return path


def test_navigation_badge_and_shortcuts(ctx, qapp):
    from plumbgate.gui.main_window import MainWindow

    _seed(ctx)
    window = MainWindow(ctx)
    window.show()
    qapp.processEvents()
    assert window.minimumWidth() >= 1000
    assert window.minimumHeight() >= 640
    badge = window.findChild(QLabel, "pendingBadge")
    assert badge is not None
    assert badge.text() == "2"
    assert badge.isVisible()
    assert window.findChild(QLabel, "statusVersion").text() == f"v{__version__}"
    assert str(ctx.data_dir) in window.findChild(QLabel, "statusDataDir").text()

    window.show_page(1)
    assert window.findChild(QWidget, "pageApprovalQueue").isVisible()
    window.show_page(2)
    assert window.findChild(QWidget, "pageAuditTrail").isVisible()
    window.show_page(3)
    assert window.findChild(QWidget, "pageSettings").isVisible()
    window.show_page(0)

    called = []
    window.page_policy.save = lambda: called.append("save")
    window.page_policy.open_file = lambda: called.append("open")
    window.page_policy.refresh = lambda: called.append("refresh")
    window.page_policy.focus_search = lambda: called.append("find")
    window.shortcut_save.activated.emit()
    window.shortcut_open.activated.emit()
    window.shortcut_refresh.activated.emit()
    window.shortcut_find.activated.emit()
    assert called == ["save", "open", "refresh", "find"]


def test_corrupt_queue_does_not_crash_window(ctx, qapp):
    from plumbgate.gui.main_window import MainWindow

    ctx.queue_path().write_text("NOPE", encoding="utf-8")
    window = MainWindow(ctx)
    window.show()
    window.show_page(1)
    qapp.processEvents()
    banner = window.page_queue.findChild(QLabel, "banner")
    assert banner.isVisible()
    assert "corrupt" in banner.text().lower()


def test_main_reuses_qapplication(data_dir, qapp):
    from plumbgate.gui.app import main

    code = main(["--data-dir", str(data_dir)])
    assert code == 0
    assert any(widget.objectName() == "mainWindow" for widget in qapp.topLevelWidgets())


def test_rules_table_outranks_validation_and_icons(ctx, qapp):
    """Items 1 and 2: rules table stretch, checklist icons, badge on the right."""
    from PySide6.QtGui import QImage
    from PySide6.QtWidgets import QListWidget, QTableWidget

    from plumbgate.gui.icons import nav_icon
    from plumbgate.gui.main_window import MainWindow

    path = _seed(ctx)
    window = MainWindow(ctx)
    window.page_policy.load_path(path)
    window.page_policy._add_case("read_order", {}, "allow")
    window.page_policy._add_case("delete_order", {}, "allow")
    window.page_policy.run_cases_clicked()
    window.resize(1200, 760)
    window.show()
    window.show_page(0)
    qapp.processEvents()

    rules = window.page_policy.findChild(QTableWidget, "ruleTable")
    validation = window.page_policy.findChild(QListWidget, "validationList")
    cases = window.page_policy.findChild(QTableWidget, "caseTable")
    assert rules.rowCount() == 3
    assert rules.height() > validation.height()
    assert validation.height() <= 80
    assert rules.viewport().height() >= rules.rowHeight(0) * 3
    assert cases.item(0, 3).text() == "PASS"
    assert cases.item(1, 3).text() == "FAIL"

    queue = window.findChild(QPushButton, "navApprovalQueue")
    badge = queue.findChild(QLabel, "pendingBadge")
    label = queue.findChild(QLabel, "navLabel")
    icon = queue.findChild(QLabel, "navIcon")
    assert badge.isVisible()
    assert badge.geometry().left() >= label.geometry().right() - 2
    assert badge.geometry().left() > icon.geometry().right()

    samples = []
    for kind in ("policy", "queue", "audit", "settings"):
        image = nav_icon(kind, "#ffffff").pixmap(24, 24).toImage().convertToFormat(QImage.Format_RGBA8888)
        samples.append(bytes(image.constBits()))
    assert len(set(samples)) == 4
    audit = nav_icon("audit", "#ffffff").pixmap(24, 24).toImage()

    def ink(x: int, y: int) -> bool:
        return audit.pixelColor(x, y).alpha() > 40

    assert not ink(4, 12)


def test_page_screenshots(ctx, qapp):
    from PySide6.QtWidgets import QTableWidget

    from plumbgate.gui.main_window import MainWindow

    path = _seed(ctx)
    ctx.set_theme_preference("dark")
    window = MainWindow(ctx)
    page = window.page_policy
    page.load_path(path)
    page._add_case("read_order", {}, "allow")
    page._add_case("delete_order", {}, "allow")
    page.run_cases_clicked()
    page.findChild(QLineEdit, "simAction").setText("refund_order")
    page.findChild(QPushButton, "btnSimulate").click()
    window.page_queue.findChild(QLineEdit, "reviewerName").setText("ada")
    qapp.processEvents()
    cases = page.findChild(QTableWidget, "caseTable")
    assert cases.item(0, 3).text() == "PASS"
    assert cases.item(1, 3).text() == "FAIL"

    shots = []
    pages = ("policy_studio", "approval_queue", "audit_trail", "settings")
    for theme in ("dark", "light"):
        ctx.set_theme_preference(theme)
        qapp.processEvents()
        for index, name in enumerate(pages):
            window.show_page(index)
            qapp.processEvents()
            shots.append(grab(window, f"{name}_{theme}"))
    assert len(shots) == 8
    for shot in shots:
        assert shot.exists()
        assert shot.stat().st_size > 1000
