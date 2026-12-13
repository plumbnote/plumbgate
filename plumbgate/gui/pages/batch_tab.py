"""Batch Policy Simulator: replay a JSONL tool-call log against the policy being edited."""
from __future__ import annotations

from pathlib import Path
from typing import Callable

from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (
    QFileDialog,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from plumbgate.batch import (
    BatchResult,
    DECISIONS,
    export_batch_csv,
    load_tool_calls,
    simulate_batch,
)
from plumbgate.policy import Policy, PolicyError

from plumbgate.gui.theme import current_tokens
from plumbgate.gui.widgets.banner import Banner
from plumbgate.gui.widgets.empty_state import EmptyState

MAX_ROWS_SHOWN = 2000
_TONES = {"allow": "success", "request_approval": "warning", "deny": "danger"}  # palette fields


def open_log_dialog(parent, title: str, start: str, file_filter: str):
    """File dialog wrapper. Tests patch this, not QFileDialog."""
    return QFileDialog.getOpenFileName(parent, title, start, file_filter)


def save_csv_dialog(parent, title: str, start: str, file_filter: str):
    """File dialog wrapper. Tests patch this, not QFileDialog."""
    return QFileDialog.getSaveFileName(parent, title, start, file_filter)


class BatchSimulatorTab(QWidget):
    """Read-only what-if: nothing is executed, queued, or written to the audit log."""

    def __init__(self, get_policy: Callable[[], Policy], start_dir: Callable[[], Path], parent=None) -> None:
        super().__init__(parent)
        self.setObjectName("batchTab")
        self._get_policy = get_policy
        self._start_dir = start_dir
        self._calls: list = []
        self._skipped: list = []
        self._source = ""
        self.result: BatchResult | None = None
        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.setInterval(300)
        self._timer.timeout.connect(self.rerun)
        self._build()

    def _build(self) -> None:
        root = QVBoxLayout(self)
        root.setContentsMargins(0, 8, 0, 0)
        root.setSpacing(6)
        row = QHBoxLayout()
        self.btn_import = QPushButton("Import log…")
        self.btn_import.setObjectName("batchImportBtn")
        self.btn_import.setToolTip("Load a JSONL file of tool calls ({\"action\": ..., \"params\": {...}} per line)")
        self.btn_export = QPushButton("Export CSV…")
        self.btn_export.setObjectName("batchExportBtn")
        self.btn_export.setToolTip("Save the per-call decisions as CSV")
        self.btn_export.setEnabled(False)
        self.summary = QLabel("No log loaded.")
        self.summary.setObjectName("batchSummary")
        self.summary.setAccessibleName("Batch summary")
        row.addWidget(self.btn_import)
        row.addWidget(self.btn_export)
        row.addWidget(self.summary, 1)
        root.addLayout(row)

        self.banner = Banner()
        self.banner.setObjectName("batchBanner")
        root.addWidget(self.banner)

        self.empty = EmptyState(
            "Replay a tool-call log against this policy",
            "Import a JSONL log with one call per line, for example "
            '{"action": "refund_order", "params": {"amount": 5}}. '
            "You see how many calls would be allowed, sent for approval, or denied. Nothing is executed.",
            object_name="batchEmpty",
            icon="file-down",
        )
        self.empty.add_button("Import log…", "batchEmptyImportBtn", self.import_log, primary=True)
        self.empty.finish()
        root.addWidget(self.empty)

        self.breakdown = QTableWidget(0, 4)
        self.breakdown.setObjectName("batchBreakdown")
        self.breakdown.setHorizontalHeaderLabels(["Action", *DECISIONS])
        self.breakdown.setEditTriggers(QTableWidget.NoEditTriggers)
        self.breakdown.verticalHeader().setVisible(False)
        self.breakdown.horizontalHeader().setStretchLastSection(True)
        self.breakdown.setMaximumHeight(130)
        self.breakdown.setAccessibleName("Breakdown by action")
        root.addWidget(self.breakdown)

        self.table = QTableWidget(0, 5)
        self.table.setObjectName("batchTable")
        self.table.setHorizontalHeaderLabels(["Line", "Action", "Decision", "Reason", "Risk"])
        self.table.setEditTriggers(QTableWidget.NoEditTriggers)
        self.table.setSelectionBehavior(QTableWidget.SelectRows)
        self.table.verticalHeader().setVisible(False)
        self.table.horizontalHeader().setStretchLastSection(True)
        self.table.setAccessibleName("Simulated decisions")
        root.addWidget(self.table, 1)

        self.btn_import.clicked.connect(self.import_log)
        self.btn_export.clicked.connect(self.export_csv)
        self._set_results_visible(False)

    def _set_results_visible(self, visible: bool) -> None:
        self.breakdown.setVisible(visible)
        self.table.setVisible(visible)
        self.empty.setVisible(not visible)

    # -- actions -----------------------------------------------------------------

    def import_log(self) -> None:
        path, _selected = open_log_dialog(
            self, "Import tool-call log", str(self._start_dir()), "JSONL (*.jsonl *.json *.log *.txt);;All files (*)"
        )
        if path:
            self.load_file(Path(path))

    def load_file(self, path: Path) -> None:
        try:
            calls, skipped = load_tool_calls(path)
        except (OSError, UnicodeDecodeError) as exc:
            self.banner.show_warning(f"Could not read {path.name}: {exc}")
            return
        self._calls, self._skipped, self._source = calls, skipped, path.name
        self.rerun()

    def on_policy_changed(self) -> None:
        """Debounced re-run so typing in the rule table stays responsive."""
        if self._calls or self._skipped:
            self._timer.start()

    def rerun(self) -> None:
        if not (self._calls or self._skipped):
            return
        try:
            policy = self._get_policy()
        except PolicyError:
            self.result = None
            self.btn_export.setEnabled(False)
            self.summary.setText("Fix the policy validation issues to simulate.")
            self._set_results_visible(False)
            return
        self.result = simulate_batch(policy, self._calls, self._skipped)
        self._render()

    def export_csv(self) -> None:
        if self.result is None:
            return
        suggested = str(self._start_dir() / "batch-simulation.csv")
        path, _selected = save_csv_dialog(self, "Export simulation", suggested, "CSV (*.csv)")
        if not path:
            return
        target = Path(path)
        if target.suffix.lower() != ".csv":
            target = target.with_suffix(".csv")
        try:
            export_batch_csv(self.result, target)
        except OSError as exc:
            self.banner.show_warning(str(exc))
            return
        self.banner.show_info(f"Exported {len(self.result.rows)} rows to {target.name}.")

    # -- rendering ---------------------------------------------------------------

    def _render(self) -> None:
        result = self.result
        assert result is not None
        counts = result.counts
        total = len(result.rows)
        self.summary.setText(
            f"{self._source}: {total} call{'s' if total != 1 else ''}  ·  "
            f"allow {counts['allow']}  ·  request_approval {counts['request_approval']}  ·  deny {counts['deny']}"
        )
        notes = []
        if result.skipped:
            first = ", ".join(f"line {n} ({why})" for n, why in result.skipped[:3])
            more = f" and {len(result.skipped) - 3} more" if len(result.skipped) > 3 else ""
            notes.append(f"Skipped {len(result.skipped)} unreadable line(s): {first}{more}.")
        if total > MAX_ROWS_SHOWN:
            notes.append(f"Showing the first {MAX_ROWS_SHOWN} of {total} rows; the CSV export has all of them.")
        if result.skipped:
            self.banner.show_warning(" ".join(notes))
        elif notes:
            self.banner.show_info(" ".join(notes))
        else:
            self.banner.clear_message()

        by_action = result.by_action()
        self.breakdown.setRowCount(len(by_action))
        for row, (action, per) in enumerate(sorted(by_action.items())):
            self.breakdown.setItem(row, 0, QTableWidgetItem(action))
            for col, decision in enumerate(DECISIONS, 1):
                self.breakdown.setItem(row, col, QTableWidgetItem(str(per.get(decision, 0))))

        shown = result.rows[:MAX_ROWS_SHOWN]
        tones = current_tokens()
        self.table.setRowCount(len(shown))
        for row, item in enumerate(shown):
            self.table.setItem(row, 0, QTableWidgetItem(str(item.line)))
            self.table.setItem(row, 1, QTableWidgetItem(item.action))
            decision_item = QTableWidgetItem(item.decision)
            decision_item.setForeground(QColor(getattr(tones, _TONES.get(item.decision, "neutral"))))
            self.table.setItem(row, 2, decision_item)
            self.table.setItem(row, 3, QTableWidgetItem(item.reason))
            self.table.setItem(row, 4, QTableWidgetItem(item.risk))
            self.table.item(row, 0).setData(Qt.UserRole, item.params)
        self.btn_export.setEnabled(total > 0)
        self._set_results_visible(total > 0)
        if total == 0:
            self.empty.title.setText("No readable tool calls in that file")
