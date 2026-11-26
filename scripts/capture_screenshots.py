"""Generate dark and light screenshots of all four PlumbGate GUI pages."""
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
from PySide6.QtWidgets import QApplication, QLineEdit, QPushButton

from plumbgate.approvals import ApprovalQueue
from plumbgate.audit import AuditLog
from plumbgate.gui.context import GuiContext
from plumbgate.gui.main_window import MainWindow
from plumbgate.gui.theme import install_fonts

OUT_DIR = REPO_ROOT / "assets" / "screenshots"
TARGET_WIDTH = 960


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
            {
                "action": "refund_eur",
                "decision": "allow",
                "reason": "small EUR auto-refund",
                "match": {"currency": "EUR"},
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


def _grab(window: MainWindow, out_path: Path) -> None:
    window.resize(1160, 720)
    window.show()
    QApplication.processEvents()
    QTest.qWait(40)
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

        for theme in ("dark", "light"):
            ctx = GuiContext(data_dir=data_dir, providers_path=providers_path)
            ctx.set_theme_preference(theme)
            ctx.set_reviewer("alice")
            window = MainWindow(ctx)
            window.page_policy.load_path(policy_path)
            window.page_policy.findChild(QLineEdit, "simAction").setText("refund_order")
            window.page_policy.findChild(QPushButton, "btnSimulate").click()

            for idx, slug in pages:
                window.show_page(idx)
                QApplication.processEvents()
                out_file = OUT_DIR / f"{slug}_{theme}.png"
                _grab(window, out_file)
                print(f"Saved {out_file.relative_to(REPO_ROOT)} ({out_file.stat().st_size} bytes)")

            window.stop_timers()
            window.close()
            window.deleteLater()
            app.processEvents()

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
