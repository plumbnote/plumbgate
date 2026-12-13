"""Filterable audit trail with export of the current view."""
from __future__ import annotations

import json
from datetime import datetime, time, timedelta, timezone
from pathlib import Path

from PySide6.QtCore import QDate, Qt, QTimer
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDateEdit,
    QFileDialog,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QPlainTextEdit,
    QPushButton,
    QSplitter,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from plumbgate.audit import export_entries

from plumbgate.gui.context import GuiContext
from plumbgate.gui.health import jsonl_warning
from plumbgate.gui.persist import bind_splitter
from plumbgate.gui.widgets.banner import Banner
from plumbgate.gui.widgets.empty_state import EmptyState


def save_file_dialog(parent, title: str, start: str, file_filter: str):
    """File dialog wrapper. Tests patch this, not QFileDialog."""
    return QFileDialog.getSaveFileName(parent, title, start, file_filter)


_COLUMNS = (
    "ts",
    "event",
    "action",
    "decision",
    "policy",
    "request_id",
    "reviewer",
    "outcome",
    "reason",
)
_HEADERS = (
    "Time",
    "Event",
    "Action",
    "Decision",
    "Policy",
    "Request id",
    "Reviewer",
    "Outcome",
    "Reason",
)
_EVENTS = (
    "All",
    "decision",
    "approval_requested",
    "approval_approved",
    "approval_rejected",
    "approval_cancelled",
    "approval_consumed",
    "blocked",
    "executed",
)
_DECISIONS = ("All", "allow", "request_approval", "deny")


def local_day_bounds(first, last):
    """UTC-aware bounds covering the user's local calendar days ``first`` .. ``last`` inclusive."""
    since = datetime.combine(first, time.min).astimezone()
    until = datetime.combine(last + timedelta(days=1), time.min).astimezone() - timedelta(microseconds=1)
    return since, until


class AuditTrailPage(QWidget):
    """Search and export the append-only audit log."""

    def __init__(self, ctx: GuiContext, parent=None) -> None:
        super().__init__(parent)
        self.setObjectName("pageAuditTrail")
        self.ctx = ctx
        self._entries: list[dict] = []
        self._mtime = -1.0
        self._loaded = False
        self._build()
        self.refresh(force=True)
        self._timer = QTimer(self)
        self._timer.setInterval(1500)
        self._timer.timeout.connect(lambda: self.refresh(force=False))
        self._timer.start()

    def _build(self) -> None:
        root = QVBoxLayout(self)
        root.setContentsMargins(24, 20, 24, 16)
        root.setSpacing(8)
        title = QLabel("Audit Trail")
        title.setObjectName("sectionTitle")
        title.setProperty("role", "pageTitle")
        root.addWidget(title)
        self.banner = Banner()
        root.addWidget(self.banner)

        filters = QHBoxLayout()
        self.search = QLineEdit()
        self.search.setObjectName("auditSearch")
        self.search.setPlaceholderText("Search audit events")
        self.search.setToolTip("Search the audit log (Ctrl+F)")
        self.search.setAccessibleName("Search audit events")
        self.event_filter = QComboBox()
        self.event_filter.setObjectName("eventFilter")
        self.event_filter.addItems(list(_EVENTS))
        self.event_filter.setToolTip("Filter by event name")
        self.event_filter.setAccessibleName("Event filter")
        self.decision_filter = QComboBox()
        self.decision_filter.setObjectName("decisionFilter")
        self.decision_filter.addItems(list(_DECISIONS))
        self.decision_filter.setToolTip("Filter by decision")
        self.decision_filter.setAccessibleName("Decision filter")
        self.filter_dates = QCheckBox("Date range")
        self.filter_dates.setObjectName("filterDates")
        self.filter_dates.setToolTip("Limit rows to the selected dates")
        today = QDate.currentDate()
        self.date_from = QDateEdit()
        self.date_from.setObjectName("dateFrom")
        self.date_from.setCalendarPopup(True)
        self.date_from.setDisplayFormat("yyyy-MM-dd")
        self.date_from.setDate(today)
        self.date_from.hide()
        self.date_to = QDateEdit()
        self.date_to.setObjectName("dateTo")
        self.date_to.setCalendarPopup(True)
        self.date_to.setDisplayFormat("yyyy-MM-dd")
        self.date_to.setDate(today)
        self.date_to.hide()
        self.btn_refresh = QPushButton("Refresh")
        self.btn_refresh.setObjectName("btnRefresh")
        self.btn_refresh.setToolTip("Reload the audit log (F5)")
        self.btn_export = QPushButton("Export…")
        self.btn_export.setObjectName("btnExport")
        self.btn_export.setToolTip("Export the filtered view to JSON, CSV, Markdown, or JSONL")
        filters.addWidget(self.search, 2)
        filters.addWidget(self.event_filter)
        filters.addWidget(self.decision_filter)
        filters.addWidget(self.filter_dates)
        filters.addWidget(self.date_from)
        filters.addWidget(self.date_to)
        filters.addWidget(self.btn_refresh)
        filters.addWidget(self.btn_export)
        root.addLayout(filters)

        self.providers_strip = QLabel("Providers: none configured (~/.plumbnote/providers.json)")
        self.providers_strip.setObjectName("providersStrip")
        self.providers_strip.setProperty("role", "muted")
        self.providers_strip.setWordWrap(True)
        self.providers_strip.setToolTip("Read-only provider names and models. Secrets are never shown.")
        root.addWidget(self.providers_strip)

        self.empty_state = EmptyState(
            "No audit events yet",
            "Every decision, approval request, and review is recorded here by the gate or the CLI "
            "(python -m plumbgate run ... --audit audit.jsonl). Events appear as soon as they happen.",
            object_name="auditEmpty",
            icon="list-checks",
        )
        self.empty_state.finish()
        root.addWidget(self.empty_state)

        splitter = QSplitter()
        self.table = QTableWidget(0, len(_COLUMNS))
        self.table.setObjectName("auditTable")
        self.table.setHorizontalHeaderLabels(list(_HEADERS))
        header = self.table.horizontalHeader()
        header.setStretchLastSection(True)
        header.setSectionResizeMode(QHeaderView.ResizeToContents)
        # Left-aligned: a centred title of the wide last column (Reason) sat off-screen, so it looked unlabelled.
        header.setDefaultAlignment(Qt.AlignLeft | Qt.AlignVCenter)
        self.table.setTextElideMode(Qt.ElideNone)
        self.table.setSelectionBehavior(QTableWidget.SelectRows)
        self.table.setSelectionMode(QTableWidget.SingleSelection)
        self.table.setEditTriggers(QTableWidget.NoEditTriggers)
        self.table.verticalHeader().setVisible(False)
        splitter.addWidget(self.table)
        self.detail = QPlainTextEdit()
        self.detail.setObjectName("auditDetail")
        self.detail.setReadOnly(True)
        self.detail.setToolTip("Full JSON for the selected audit row")
        splitter.addWidget(self.detail)
        splitter.setStretchFactor(0, 4)
        splitter.setStretchFactor(1, 1)
        bind_splitter(self.ctx, splitter, "audit")
        root.addWidget(splitter, 1)

        self.search.textChanged.connect(lambda _t: self.refresh(force=True))
        self.event_filter.currentIndexChanged.connect(lambda _i: self.refresh(force=True))
        self.decision_filter.currentIndexChanged.connect(lambda _i: self.refresh(force=True))
        self.filter_dates.toggled.connect(self._toggle_dates)
        self.date_from.dateChanged.connect(lambda _d: self.refresh(force=True))
        self.date_to.dateChanged.connect(lambda _d: self.refresh(force=True))
        self.btn_refresh.clicked.connect(lambda: self.refresh(force=True))
        self.btn_export.clicked.connect(self.export_view)
        self.table.itemSelectionChanged.connect(self._show_selected)
        self.ctx.providers_changed.connect(self._refresh_providers)

    def refresh(self, force: bool = False) -> None:
        path = self.ctx.audit_path()
        warning = jsonl_warning(path)
        if warning:
            self.banner.show_warning(warning)
        elif not path.exists():
            self.banner.show_info("No audit log yet.")
        elif self.banner.property("level") in {"warn", "info"} and "Exported" not in self.banner.text():
            self.banner.clear_message()
        try:
            audit = self.ctx.make_audit()
            mtime = audit.mtime()
        except Exception as exc:
            self.banner.show_warning(f"Could not open the audit log: {exc}")
            return
        if not force and self._loaded and mtime == self._mtime:
            self._refresh_providers()
            return
        self._mtime = mtime
        self._loaded = True
        text = self.search.text().strip() or None
        event = self.event_filter.currentText()
        decision = self.decision_filter.currentText()
        since = None
        until = None
        if self.filter_dates.isChecked():
            since, until = local_day_bounds(self.date_from.date().toPython(), self.date_to.date().toPython())
        try:
            entries = audit.query(
                text=text,
                events=None if event == "All" else event,
                decisions=None if decision == "All" else decision,
                since=since,
                until=until,
                newest_first=True,
            )
        except Exception as exc:
            self.banner.show_warning(f"Could not query the audit log: {exc}")
            return
        self._entries = list(entries)
        self.table.setRowCount(0)
        for entry in self._entries:
            row = self.table.rowCount()
            self.table.insertRow(row)
            for column, key in enumerate(_COLUMNS):
                value = entry.get(key, "")
                if not isinstance(value, str):
                    value = "" if value is None else json.dumps(value, default=str)
                if key == "ts":
                    value = _short_ts(value)
                item = QTableWidgetItem(value)
                if column == 0:
                    item.setData(Qt.UserRole, entry)
                self.table.setItem(row, column, item)
        if self.table.rowCount():
            self.table.resizeColumnsToContents()
            self.table.selectRow(0)
        else:
            self.detail.clear()
        filtered = bool(text) or event != "All" or decision != "All" or self.filter_dates.isChecked()
        self.empty_state.title.setText("No events match these filters" if filtered else "No audit events yet")
        self.empty_state.setVisible(self.table.rowCount() == 0)
        self._refresh_providers()

    def _toggle_dates(self, checked: bool) -> None:
        self.date_from.setVisible(checked)
        self.date_to.setVisible(checked)
        self.refresh(force=True)

    def focus_search(self) -> None:
        self.search.setFocus()
        self.search.selectAll()

    def export_view(self) -> None:
        suggested = str(self.ctx.data_dir / "audit-export.json")
        path, selected = save_file_dialog(
            self,
            "Export audit view",
            suggested,
            "JSON (*.json);;CSV (*.csv);;Markdown (*.md);;JSONL (*.jsonl)",
        )
        if not path:
            return
        fmt = _format_for(path, selected)
        try:
            export_entries(self._entries, fmt, path)
        except (OSError, ValueError) as exc:
            self.banner.show_warning(str(exc))
            return
        self.banner.show_info(f"Exported {len(self._entries)} entries.")

    def _show_selected(self) -> None:
        row = self.table.currentRow()
        if row < 0:
            self.detail.clear()
            return
        item = self.table.item(row, 0)
        entry = item.data(Qt.UserRole) if item is not None else None
        if not isinstance(entry, dict):
            self.detail.clear()
            return
        self.detail.setPlainText(json.dumps(entry, indent=2, default=str))

    def _refresh_providers(self) -> None:
        lines = self.ctx.provider_lines()
        if not lines:
            self.providers_strip.setText("Providers: none configured (~/.plumbnote/providers.json)")
            return
        self.providers_strip.setText("Providers: " + "  |  ".join(lines))


def _short_ts(value: str) -> str:
    """Show a UTC audit timestamp in local time, matching the local-day date filter."""
    text = (value or "").strip()
    try:
        ts = datetime.fromisoformat(text.replace("Z", "+00:00"))
    except ValueError:
        return text
    return (ts if ts.tzinfo else ts.replace(tzinfo=timezone.utc)).astimezone().strftime("%Y-%m-%d %H:%M")


def _format_for(path: str, selected: str) -> str:
    """Pick json, csv, or jsonl from the file suffix, then the dialog filter.

    The suffix wins. A directory name that happens to contain "csv" or "json"
    must not change the format.
    """
    suffix = Path(path).suffix.lower()
    if suffix == ".jsonl":
        return "jsonl"
    if suffix == ".csv":
        return "csv"
    if suffix in (".md", ".markdown"):
        return "md"
    if suffix == ".json":
        return "json"
    label = (selected or "").lower()
    if "jsonl" in label:
        return "jsonl"
    if "csv" in label:
        return "csv"
    if "markdown" in label:
        return "md"
    return "json"
