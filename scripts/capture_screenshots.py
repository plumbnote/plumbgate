"""Generate privacy-scrubbed dark and light screenshots of all four PlumbGate GUI pages."""
from __future__ import annotations

import json
import os
import sys
import tempfile
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

os.environ["QT_QPA_PLATFORM"] = "offscreen"

from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import (
    QApplication,
    QComboBox,
    QLabel,
    QLineEdit,
    QListWidget,
    QPlainTextEdit,
    QPushButton,
    QStatusBar,
    QTableWidget,
)

from plumbgate.approvals import ApprovalQueue
from plumbgate.audit import AuditLog
from plumbgate.gui.context import GuiContext
from plumbgate.gui.main_window import MainWindow
from plumbgate.gui.theme import install_fonts

OUT_DIR = REPO_ROOT / "assets" / "screenshots"
TARGET_WIDTH = 960
NEUTRAL_DATA_DIR = "~/.plumbgate"
NEUTRAL_POLICY_PATH = "~/.plumbgate/policies/support-refunds.json"


def _seed(data_dir: Path, providers_path: Path) -> Path:
    policy = {
        "name": "support-refunds",
        "default": "deny",
        "rules": [
            {"action": "read_order", "decision": "allow", "reason": "read-only lookup"},
            {
                "action": "refund_order",
                "decision": "request_approval",
                "reason": "refunds need human review",
            },
            {"action": "delete_order", "decision": "deny", "reason": "destructive action"},
        ],
    }
    policy_path = data_dir / "policies" / "support-refunds.json"
    policy_path.parent.mkdir(parents=True, exist_ok=True)
    policy_path.write_text(json.dumps(policy, indent=2) + "\n", encoding="utf-8")

    queue = ApprovalQueue(data_dir / "queue.json")
    queue.submit("refund_order", {"order_id": "ORD-1001", "amount": 2500, "currency": "USD"}, "support-refunds", "support-agent")
    queue.submit("refund_order", {"order_id": "ORD-1002", "amount": 45, "currency": "USD"}, "support-refunds", "support-agent")
    approved = queue.submit("read_order", {"order_id": "ORD-1003"}, "support-refunds", "support-agent")
    queue.approve(approved.id, "alice", "verified ticket")

    audit = AuditLog(data_dir / "audit.jsonl")
    audit.record("decision", action="read_order", decision="allow", policy="support-refunds", reason="read-only lookup")
    audit.record(
        "approval_requested",
        action="refund_order",
        decision="request_approval",
        policy="support-refunds",
        request_id="req-1001",
        reason="refunds need human review",
        params={"order_id": "ORD-1001", "amount": 2500},
    )
    audit.record(
        "approval_approved",
        action="read_order",
        decision="allow",
        policy="support-refunds",
        request_id=approved.id,
        reviewer="alice",
        reason="verified ticket",
    )
    audit.record(
        "blocked",
        action="delete_order",
        decision="deny",
        policy="support-refunds",
        reason="destructive action",
    )

    providers_path.write_text(
        json.dumps(
            {
                "providers": [
                    {
                        "id": "openai",
                        "name": "OpenAI",
                        "type": "openai",
                        "enabled": True,
                        "default_model": "gpt-4o-mini",
                    },
                    {
                        "id": "ollama",
                        "name": "Local Ollama",
                        "type": "ollama",
                        "enabled": True,
                        "default_model": "llama3.1",
                    },
                ]
            },
            indent=2,
        ),
        encoding="utf-8",
    )
    return policy_path


def _scrub_paths(window: MainWindow) -> None:
    """Replace machine-specific temp paths with neutral display strings."""
    window.status_dir.setText(NEUTRAL_DATA_DIR)
    window.page_settings.data_dir.setText(NEUTRAL_DATA_DIR)
    window.page_policy.policy_path.setText(NEUTRAL_POLICY_PATH)


def _populate_test_runner(window: MainWindow) -> None:
    """Seed Policy Studio test runner with both PASS and FAIL rows."""
    studio = window.page_policy
    studio.case_table.setRowCount(0)
    studio._add_case("read_order", {}, "allow")
    studio._add_case("refund_order", {"amount": 250}, "request_approval")
    studio._add_case("delete_order", {}, "allow")  # intentional FAIL row for demo clarity
    studio.run_cases_clicked()


def _assert_no_private_widget_text(window: MainWindow, real_data_dir: Path) -> None:
    """Walk all rendered Qt text widgets before grab() to block path/username leaks."""
    username = (os.environ.get("USERNAME") or os.environ.get("USER") or "").strip()
    forbidden = [
        "c:\\users",
        "appdata",
        "/users/",
        str(real_data_dir).lower(),
        str(real_data_dir.parent).lower(),
    ]
    if username and len(username) >= 3:
        forbidden.append(username.lower())

    texts: list[tuple[str, str]] = []
    for lbl in window.findChildren(QLabel):
        texts.append((lbl.objectName() or "QLabel", lbl.text()))
    for edit in window.findChildren(QLineEdit):
        texts.append((edit.objectName() or "QLineEdit", edit.text()))
    for plain in window.findChildren(QPlainTextEdit):
        texts.append((plain.objectName() or "QPlainTextEdit", plain.toPlainText()))
    for sb in window.findChildren(QStatusBar):
        texts.append((sb.objectName() or "QStatusBar", sb.currentMessage()))
    for combo in window.findChildren(QComboBox):
        texts.append((combo.objectName() or "QComboBox", combo.currentText()))
    for lst in window.findChildren(QListWidget):
        for i in range(lst.count()):
            item = lst.item(i)
            if item is not None:
                texts.append((f"{lst.objectName() or 'QListWidget'}[{i}]", item.text()))
    for tbl in window.findChildren(QTableWidget):
        for r in range(tbl.rowCount()):
            for c in range(tbl.columnCount()):
                item = tbl.item(r, c)
                if item is not None:
                    texts.append((f"{tbl.objectName() or 'QTableWidget'}[{r},{c}]", item.text()))

    for widget_name, text in texts:
        lowered = (text or "").lower()
        for bad in forbidden:
            if bad and bad in lowered:
                raise RuntimeError(
                    f"Privacy check failed in widget {widget_name!r}: found {bad!r} in {text!r}"
                )


def _grab(window: MainWindow, out_path: Path, real_data_dir: Path) -> None:
    _scrub_paths(window)
    window.resize(1200, 760)
    window.show()
    QApplication.processEvents()
    QTest.qWait(40)
    _assert_no_private_widget_text(window, real_data_dir)
    pixmap = window.grab()
    if pixmap.width() > TARGET_WIDTH:
        pixmap = pixmap.scaledToWidth(TARGET_WIDTH, Qt.SmoothTransformation)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    if not pixmap.save(str(out_path), "PNG", 0):
        raise RuntimeError(f"Failed to save {out_path}")


def main() -> int:
    app = QApplication.instance() or QApplication([])
    install_fonts(app)
    OUT_DIR.mkdir(parents=True, exist_ok=True)

    pages = [
        (0, "policy_studio"),
        (1, "approval_queue"),
        (2, "audit_trail"),
        (3, "settings"),
    ]

    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        data_dir = root / "data"
        providers_path = root / "providers.json"
        policy_path = _seed(data_dir, providers_path)
        os.environ["PLUMBGATE_HOME"] = str(data_dir)

        for theme in ("dark", "light"):
            ctx = GuiContext(data_dir=data_dir, providers_path=providers_path)
            ctx.set_theme_preference(theme)
            ctx.set_reviewer("alice")
            window = MainWindow(ctx)
            window.page_policy.load_path(policy_path)
            window.page_policy.findChild(QLineEdit, "simAction").setText("refund_order")
            window.page_policy.findChild(QPushButton, "btnSimulate").click()
            _populate_test_runner(window)

            for idx, slug in pages:
                window.show_page(idx)
                QApplication.processEvents()
                out_file = OUT_DIR / f"{slug}_{theme}.png"
                _grab(window, out_file, data_dir)
                print(f"Saved {out_file.relative_to(REPO_ROOT)} ({out_file.stat().st_size} bytes)")

            window.stop_timers()
            window.close()
            window.deleteLater()
            app.processEvents()

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
