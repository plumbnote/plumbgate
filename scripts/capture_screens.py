"""Capture every PlumbGate screen for the UI audit (docs/UI_AUDIT.md).

    python scripts/capture_screens.py <repo_root> <out_dir>

Set PG_SHOTS_DIR to an empty neutral folder (for example C:\\plumbgate-demo) to keep your user name out of
the captured paths.

Renders the real app offscreen against a throwaway data directory seeded with a neutral demo
policy, three approval requests and a few audit events (nothing from the real home folder), and
saves each screen with QWidget.grab(). Run it once against the old code and once against the new.
"""
from __future__ import annotations

import json
import os
import sys
import tempfile
from pathlib import Path

os.environ["QT_QPA_PLATFORM"] = "offscreen"
os.environ["PLUMBGATE_NO_UPDATE_CHECK"] = "1"
ROOT = Path(sys.argv[1]).resolve()
OUT = Path(sys.argv[2]).resolve()
sys.path.insert(0, str(ROOT))
# A neutral folder, so no user name appears in the status bar or the policy path of the screenshots.
TMP = Path(os.environ.get("PG_SHOTS_DIR") or tempfile.mkdtemp(prefix="pgshots-"))
os.environ["PLUMBGATE_HOME"] = str(TMP / "seeded")
os.environ["PLUMBNOTE_HOME"] = str(TMP / "plumbnote")

from PySide6.QtCore import QSize  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from plumbgate.approvals import ApprovalQueue  # noqa: E402
from plumbgate.audit import AuditLog  # noqa: E402
from plumbgate.gui.context import GuiContext  # noqa: E402
from plumbgate.gui.main_window import MainWindow  # noqa: E402
from plumbgate.gui.theme import install_fonts  # noqa: E402

POLICY = {
    "name": "support-refunds",
    "default": "deny",
    "rules": [
        {"action": "read_order", "decision": "allow",
         "params": {"order_id": {"type": "string", "pattern": "A-[0-9]{4}"}}},
        {"action": "refund_order", "decision": "request_approval", "reason": "refunds need review",
         "params": {"order_id": {"type": "string"}, "amount": {"type": "number", "min": 0.01, "max": 500}}},
        {"action": "delete_order", "decision": "deny", "reason": "destructive"},
    ],
}


def seed(home: Path) -> None:
    (home / "policies").mkdir(parents=True, exist_ok=True)
    (home / "policies" / "support-refunds.json").write_text(json.dumps(POLICY, indent=2) + "\n", encoding="utf-8")
    ctx = GuiContext(data_dir=home)
    queue = ApprovalQueue(ctx.queue_path())
    queue.submit("refund_order", {"order_id": "A-1001", "amount": 250}, "support-refunds", "agent")
    queue.submit("refund_order", {"order_id": "A-1002", "amount": 40}, "support-refunds", "agent")
    done = queue.submit("refund_order", {"order_id": "A-1003", "amount": 12}, "support-refunds", "agent")
    queue.approve(done.id, "alice", "customer called")
    audit = AuditLog(ctx.audit_path())
    audit.record("decision", action="read_order", decision="allow", policy="support-refunds", reason="matched rule")
    audit.record("approval_requested", action="refund_order", decision="request_approval",
                 policy="support-refunds", request_id="req-1001", reason="refunds need review")
    audit.record("decision", action="delete_order", decision="deny", policy="support-refunds", reason="destructive")


def settle(ms: int = 60) -> None:
    QApplication.processEvents()
    QTest.qWait(ms)


def shot(widget, name: str) -> None:
    settle()
    OUT.mkdir(parents=True, exist_ok=True)
    if not widget.grab().save(str(OUT / f"{name}.png")):
        raise SystemExit(f"could not save {name}")


def window_for(home: Path, theme: str, size: QSize) -> MainWindow:
    ctx = GuiContext(data_dir=home)
    ctx.set_theme_preference(theme)
    window = MainWindow(ctx)
    window.resize(size)
    window.show()
    policy = home / "policies" / "support-refunds.json"
    if policy.exists():
        studio = window.page_policy
        studio.load_path(policy)
        studio.sim_action.setText("refund_order")
        studio.sim_params.setPlainText('{"order_id": "A-1001", "amount": 40}')
        studio.simulate()
        studio._add_case("read_order", {"order_id": "A-1001"}, "allow")
        studio._add_case("refund_order", {"order_id": "A-1001", "amount": 40}, "request_approval")
        studio._add_case("delete_order", {}, "deny")
        studio.run_cases_clicked()
    settle(120)
    return window


def main() -> int:
    app = QApplication.instance() or QApplication(["capture"])
    install_fonts(app)
    seeded = TMP / "seeded"
    seed(seeded)
    empty = TMP / "empty"
    (empty / "policies").mkdir(parents=True)
    pages = ("policy", "queue", "audit", "settings")
    for theme in ("dark", "light"):
        window = window_for(seeded, theme, QSize(1280, 800))
        for index, page in enumerate(pages):
            window.show_page(index)
            if page == "queue" and window.page_queue.queue_table.rowCount():
                window.page_queue.queue_table.selectRow(0)
            shot(window, f"{page}-{theme}-1280x800")
        window.show_page(1)
        window.resize(900, 600)
        shot(window, f"queue-{theme}-900x600")
        window.resize(1280, 800)
        window.show_page(0)
        guide = window.open_guide("queue")
        guide.go(1)
        settle(120)
        shot(window, f"guide-window-{theme}")
        shot(guide, f"guide-dialog-{theme}")
        guide.close()
        window.close()
        empty_window = window_for(empty, theme, QSize(1280, 800))
        for index, page in enumerate(pages[:3]):
            empty_window.show_page(index)
            shot(empty_window, f"empty-{page}-{theme}")
        empty_window.close()
    print(f"saved to {OUT}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
