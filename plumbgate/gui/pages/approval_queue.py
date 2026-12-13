"""Approval queue inbox with risk review and one-click decisions."""
from __future__ import annotations

import json

from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import (
    QComboBox,
    QHBoxLayout,
    QFormLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QSplitter,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from plumbgate.approvals import ApprovalError, Request
from plumbgate.risk import assess

from plumbgate.gui.context import GuiContext
from plumbgate.gui.persist import bind_splitter
from plumbgate.gui.health import json_warning
from plumbgate.gui.widgets.banner import Banner
from plumbgate.gui.widgets.empty_state import EmptyState
from plumbgate.gui.widgets.risk_badge import RiskBadge


def confirm_question(parent, title: str, text: str):
    """Question dialog wrapper. Tests patch this, not QMessageBox."""
    return QMessageBox.question(parent, title, text)


_STATUSES = ("All", "Pending", "Approved", "Rejected", "Consumed", "Cancelled", "Expired")


def _short_ts(value: str | None) -> str:
    text = (value or "").strip()
    if len(text) >= 16 and text[10] == "T":
        return text[:10] + " " + text[11:16]
    return text


class ApprovalQueuePage(QWidget):
    """Inbox of approval requests. Decisions go through the core queue API."""

    def __init__(self, ctx: GuiContext, parent=None) -> None:
        super().__init__(parent)
        self.setObjectName("pageApprovalQueue")
        self.ctx = ctx
        self._mtime = -1.0
        self._loaded = False
        self._displayed: Request | None = None
        self._ids: list[str] = []
        self._build()
        self.reviewer_name.setText(self.ctx.reviewer())
        self.refresh(force=True)
        self._timer = QTimer(self)
        self._timer.setInterval(1500)
        self._timer.timeout.connect(lambda: self.refresh(force=False))
        self._timer.start()

    def _build(self) -> None:
        root = QVBoxLayout(self)
        root.setContentsMargins(24, 20, 24, 16)
        root.setSpacing(8)
        title = QLabel("Approval Queue")
        title.setObjectName("sectionTitle")
        title.setProperty("role", "pageTitle")
        root.addWidget(title)
        mode = QLabel(
            "Live enforcement: approving here releases one real agent call, exactly as shown, once."
        )
        mode.setObjectName("modeNote")
        mode.setWordWrap(True)
        root.addWidget(mode)
        self.banner = Banner()
        root.addWidget(self.banner)

        filters = QHBoxLayout()
        filters.addWidget(QLabel("Status"))
        self.status_filter = QComboBox()
        self.status_filter.setObjectName("statusFilter")
        self.status_filter.addItems(list(_STATUSES))
        self.status_filter.setCurrentText("Pending")
        self.status_filter.setToolTip("Filter the inbox by status")
        self.status_filter.setAccessibleName("Status filter")
        filters.addWidget(self.status_filter)
        filters.addStretch(1)
        root.addLayout(filters)

        splitter = QSplitter()
        bind_splitter(self.ctx, splitter, "queue")
        left = QWidget()
        left_layout = QVBoxLayout(left)
        left_layout.setContentsMargins(0, 0, 0, 0)
        self.queue_table = QTableWidget(0, 5)
        self.queue_table.setObjectName("queueTable")
        self.queue_table.setHorizontalHeaderLabels(
            ["Status", "Action", "Request id", "Requested (UTC)", "Risk"]
        )
        header = self.queue_table.horizontalHeader()
        header.setSectionResizeMode(2, QHeaderView.Stretch)  # the id gets the spare width, not the Risk chip
        header.setSectionResizeMode(3, QHeaderView.ResizeToContents)
        header.setSectionResizeMode(4, QHeaderView.Fixed)
        self.queue_table.setColumnWidth(4, 96)  # the risk chip is a cell widget: size the column for it
        self.queue_table.setSelectionBehavior(QTableWidget.SelectRows)
        self.queue_table.setSelectionMode(QTableWidget.SingleSelection)
        self.queue_table.verticalHeader().setVisible(False)
        self.queue_table.verticalHeader().setDefaultSectionSize(36)
        self.queue_table.horizontalHeader().setDefaultAlignment(Qt.AlignLeft | Qt.AlignVCenter)
        self.queue_table.setEditTriggers(QTableWidget.NoEditTriggers)
        self.empty_state = EmptyState(
            "Nothing waiting for review",
            "When an agent calls a tool that your policy marks request_approval, the call waits "
            "here for a reviewer. Define one in Policy Studio, or send a test call to try it.",
            object_name="queueEmpty",
            icon="inbox",
        )
        self.empty_state.add_button("Send a test call", "btnSendTestCall", self.send_test_call, primary=True)
        self.empty_state.finish()
        left_layout.addWidget(self.queue_table, 1)
        left_layout.addWidget(self.empty_state, 1)
        splitter.addWidget(left)

        detail = QWidget()
        self.detail_panel = detail
        detail_layout = QVBoxLayout(detail)
        detail_layout.setContentsMargins(8, 0, 0, 0)
        self.detail_action = QLabel("Select a request")
        self.detail_action.setObjectName("detailAction")
        self.detail_action.setProperty("role", "emptyTitle")  # subhead: the action under review
        self.detail_action.setWordWrap(True)
        detail_layout.addWidget(self.detail_action)

        id_row = QHBoxLayout()
        id_row.addWidget(QLabel("Request id"))
        self.detail_id = QLineEdit()
        self.detail_id.setObjectName("detailId")
        self.detail_id.setReadOnly(True)
        self.detail_id.setToolTip("Select and copy the request id")
        id_row.addWidget(self.detail_id, 1)
        detail_layout.addLayout(id_row)

        meta = QHBoxLayout()
        self.detail_requested = QLabel("—")
        self.detail_requested.setObjectName("detailRequestedAt")
        self.detail_status = QLabel("—")
        self.detail_status.setObjectName("detailStatus")
        self.detail_risk = RiskBadge(object_name="detailRisk")
        meta.addWidget(QLabel("Requested"))
        meta.addWidget(self.detail_requested)
        meta.addWidget(QLabel("Status"))
        meta.addWidget(self.detail_status)
        meta.addWidget(self.detail_risk)
        meta.addStretch(1)
        detail_layout.addLayout(meta)

        self.risk_reasons = QLabel("")
        self.risk_reasons.setObjectName("riskReasons")
        self.risk_reasons.setWordWrap(True)
        detail_layout.addWidget(self.risk_reasons)

        self.params_view = QPlainTextEdit()
        self.params_view.setObjectName("paramsView")
        self.params_view.setReadOnly(True)
        self.params_view.setToolTip("Full request parameters")
        detail_layout.addWidget(self.params_view, 1)

        who = QFormLayout()
        self.detail_reviewer = QLabel("—")
        self.detail_reviewer.setObjectName("detailReviewer")
        self.detail_reviewed_at = QLabel("—")
        self.detail_reviewed_at.setObjectName("detailReviewedAt")
        who.addRow("Reviewer", self.detail_reviewer)
        who.addRow("Reviewed at", self.detail_reviewed_at)
        detail_layout.addLayout(who)

        self._plain_labels()
        self.reviewer_name = QLineEdit()
        self.reviewer_name.setObjectName("reviewerName")
        self.reviewer_name.setAccessibleName("Reviewer name")
        self.reviewer_name.setPlaceholderText("Your name (required)")
        self.reviewer_name.setToolTip("Reviewer name is required and remembered")
        detail_layout.addWidget(self.reviewer_name)
        self.reviewer_note = QPlainTextEdit()
        self.reviewer_note.setObjectName("reviewerNote")
        self.reviewer_note.setAccessibleName("Reviewer note")
        self.reviewer_note.setPlaceholderText("Note (optional)")
        self.reviewer_note.setToolTip("Optional note stored with the decision")
        self.reviewer_note.setMaximumHeight(80)
        detail_layout.addWidget(self.reviewer_note)

        actions = QHBoxLayout()
        self.btn_approve = QPushButton("Approve")
        self.btn_approve.setObjectName("btnApprove")
        self.btn_approve.setProperty("variant", "primary")
        self.btn_approve.setToolTip("Approve the selected pending request")
        self.btn_reject = QPushButton("Reject")
        self.btn_reject.setObjectName("btnReject")
        self.btn_reject.setProperty("variant", "danger")
        self.btn_reject.setToolTip("Reject the selected pending request")
        self.btn_cancel = QPushButton("Cancel / revoke")
        self.btn_cancel.setObjectName("btnCancel")
        self.btn_cancel.setToolTip("Cancel a pending request, or revoke an approval that has not been used yet")
        actions.addWidget(self.btn_approve)
        actions.addWidget(self.btn_reject)
        actions.addWidget(self.btn_cancel)
        actions.addStretch(1)
        detail_layout.addLayout(actions)
        splitter.addWidget(detail)
        splitter.setStretchFactor(0, 3)
        splitter.setStretchFactor(1, 2)
        if not self.ctx.splitter_state("queue"):
            splitter.setSizes([640, 420])
        root.addWidget(splitter, 1)

        self.status_filter.currentIndexChanged.connect(lambda _i: self.refresh(force=True))
        self.queue_table.itemSelectionChanged.connect(self._on_selection)
        self.reviewer_name.textChanged.connect(self._on_reviewer_changed)
        self.btn_approve.clicked.connect(lambda: self._decide("approve"))
        self.btn_reject.clicked.connect(lambda: self._decide("reject"))
        self.btn_cancel.clicked.connect(lambda: self._decide("cancel"))

    def refresh(self, force: bool = False) -> None:
        warning = json_warning(self.ctx.queue_path())
        if warning:
            self.banner.show_warning(warning)
        elif self.banner.property("level") == "warn":
            self.banner.clear_message()
        try:
            queue = self.ctx.make_queue()
            mtime = queue.mtime()
        except Exception as exc:
            self.banner.show_warning(f"Could not open the queue: {exc}")
            return
        if not force and self._loaded and mtime == self._mtime and not warning:
            return
        self._mtime = mtime
        self._loaded = True
        if warning:
            self._ids = []
            self.queue_table.setRowCount(0)
            self._update_empty()
            self._clear_detail()
            return
        label = self.status_filter.currentText()
        status = None if label == "All" else label.lower()
        try:
            requests = queue.list(status)
        except Exception as exc:
            self.banner.show_warning(f"Could not read the queue: {exc}")
            return
        selected = self._selected_id()
        self.queue_table.blockSignals(True)
        self.queue_table.setRowCount(0)
        self._ids = []
        for request in requests:
            self._append_row(request)
        self.queue_table.blockSignals(False)
        if selected and not self._select_id(selected) and self.queue_table.rowCount():
            self.queue_table.selectRow(0)
        elif not selected and self.queue_table.rowCount() and self._displayed is None:
            self.queue_table.selectRow(0)
        self._update_empty()
        if self.queue_table.currentRow() < 0 and self._displayed is None:
            self._clear_detail()
        self._update_buttons()

    def focus_search(self) -> None:
        self.reviewer_name.setFocus()
        self.reviewer_name.selectAll()

    def _append_row(self, request: Request) -> None:
        row = self.queue_table.rowCount()
        self.queue_table.insertRow(row)
        self._ids.append(request.id)
        params = request.params if isinstance(request.params, dict) else {}
        risk = assess(request.action, params)
        values = [
            request.status,
            request.action,
            request.id,
            _short_ts(request.requested_at),
            risk.level,
        ]
        for column, value in enumerate(values):
            # The Risk cell shows a chip widget; its item keeps the level for sorting and screen readers only.
            item = QTableWidgetItem("" if column == 4 else str(value or ""))
            if column == 0:
                item.setData(Qt.UserRole, request.id)
            if column == 4:
                item.setData(Qt.AccessibleTextRole, risk.level)
                item.setData(Qt.UserRole, risk.level)
            self.queue_table.setItem(row, column, item)
        badge = RiskBadge()
        badge.set_risk(risk.level, risk.reasons)
        holder = QWidget()
        chip = QHBoxLayout(holder)
        chip.setContentsMargins(6, 2, 6, 2)
        chip.addWidget(badge)
        chip.addStretch(1)
        self.queue_table.setCellWidget(row, 4, holder)

    def _on_selection(self) -> None:
        request = self._request_for_row(self.queue_table.currentRow())
        if request is None:
            return
        self._show_request(request)

    def _request_for_row(self, row: int) -> Request | None:
        if row < 0 or row >= len(self._ids):
            return None
        try:
            return self.ctx.make_queue().get(self._ids[row])
        except ApprovalError:
            return None

    def _selected_id(self) -> str | None:
        row = self.queue_table.currentRow()
        if row < 0 or row >= len(self._ids):
            return None
        return self._ids[row]

    def _select_id(self, request_id: str) -> bool:
        if request_id not in self._ids:
            return False
        self.queue_table.selectRow(self._ids.index(request_id))
        return True

    def _plain_labels(self) -> None:
        """Request data comes from the agent: never let Qt render it as rich text (PG-06)."""
        for label in (self.detail_action, self.detail_requested, self.detail_status, self.risk_reasons,
                      self.detail_reviewer, self.detail_reviewed_at):
            label.setTextFormat(Qt.PlainText)

    def _show_request(self, request: Request) -> None:
        self._displayed = request
        params = request.params if isinstance(request.params, dict) else {}
        risk = assess(request.action, params)
        self.detail_action.setText(request.action)
        self.detail_id.setText(request.id)
        self.detail_requested.setText(_short_ts(request.requested_at) if request.requested_at else "—")
        self.detail_requested.setToolTip(request.requested_at or "")
        self.detail_status.setText(request.status)
        open_request = request.status in ("pending", "approved")
        self.detail_status.setToolTip(
            f"Expires {request.expires_at} unless used first" if open_request and request.expires_at else ""
        )
        self.detail_risk.set_risk(risk.level, risk.reasons)
        held = [f"Held by {request.policy or 'policy'}: {request.reason}"] if request.reason else []
        self.risk_reasons.setText("\n".join(held + (risk.reasons or ["No elevated risk signals"])))
        self.params_view.setPlainText(json.dumps(params, indent=2, default=str))
        self.detail_reviewer.setText(request.reviewer or "—")
        self.detail_reviewed_at.setText(request.reviewed_at or "—")
        self.reviewer_note.blockSignals(True)
        self.reviewer_note.setPlainText(request.note or "")
        self.reviewer_note.blockSignals(False)
        self.reviewer_note.setReadOnly(not open_request)
        self._update_buttons()

    def _clear_detail(self) -> None:
        self._displayed = None
        self.detail_action.setText("Select a request")
        self.detail_id.clear()
        self.detail_requested.setText("—")
        self.detail_status.setText("—")
        self.detail_reviewer.setText("—")
        self.detail_reviewed_at.setText("—")
        self.risk_reasons.clear()
        self.params_view.clear()
        self.detail_risk.set_risk("low", [])
        self._update_buttons()

    def send_test_call(self) -> None:
        """Queue a real request_approval call through the gate, so the review flow can be tried."""
        from plumbgate.gui.test_call import send_example_call

        try:
            result = send_example_call(self.ctx)
        except Exception as exc:  # e.g. the queue or audit file cannot be written
            self.banner.show_warning(f"Could not send the test call: {exc}")
            return
        if self.status_filter.currentText() not in ("Pending", "All"):
            self.status_filter.setCurrentText("Pending")
        self.refresh(force=True)
        self.banner.show_info(result.summary() + " Approve or reject it to see the audit entry.")

    def _update_empty(self) -> None:
        empty = self.queue_table.rowCount() == 0
        self.empty_state.setVisible(empty)
        self.queue_table.setVisible(not empty)
        self.detail_panel.setVisible(not empty)  # no blank form and no "low" chip for nothing

    def _on_reviewer_changed(self, text: str) -> None:
        self.ctx.set_reviewer(text.strip())
        self._update_buttons()

    def _update_buttons(self) -> None:
        request = self._displayed
        pending = request is not None and request.status == "pending"
        named = bool(self.reviewer_name.text().strip())
        self.btn_approve.setEnabled(pending and named)
        self.btn_reject.setEnabled(pending and named)
        self.btn_cancel.setEnabled(request is not None and request.status in ("pending", "approved") and named)

    def _decide(self, verb: str) -> None:
        request = self._displayed
        if request is None or request.status not in (("pending", "approved") if verb == "cancel" else ("pending",)):
            return
        reviewer = self.reviewer_name.text().strip()
        if not reviewer:
            self.banner.show_warning("Reviewer name is required.")
            self.reviewer_name.setFocus()
            return
        self.ctx.set_reviewer(reviewer)
        if verb != "cancel" and not self._confirm_high(request, verb):
            return
        note = self.reviewer_note.toPlainText().strip() or None
        warning = None
        try:
            queue = self.ctx.make_queue()
            audit = self.ctx.make_audit()
            updated = getattr(queue, verb)(request.id, reviewer, note, audit=audit)  # approve | reject | cancel
        except (ApprovalError, ValueError) as exc:
            warning = str(exc)
            try:  # a review whose audit entry failed is still saved: show what is on disk
                updated = self.ctx.make_queue().get(request.id)
            except Exception:
                updated = None
            if updated is None or updated.status == request.status:
                self.banner.show_warning(warning)
                return
        self.refresh(force=True)
        if warning:
            self.banner.show_warning(warning)
        else:
            self.banner.show_info(f"{updated.status.capitalize()} by {updated.reviewer}.")
        if not self._select_id(updated.id):
            # It left this filter's view: unhighlight the row refresh() picked, so the table does
            # not point at another request while the detail pane shows this one.
            self.queue_table.blockSignals(True)
            self.queue_table.setCurrentCell(-1, -1)
            self.queue_table.clearSelection()
            self.queue_table.blockSignals(False)
        self._show_request(updated)

    def _confirm_high(self, request: Request, verb: str) -> bool:
        params = request.params if isinstance(request.params, dict) else {}
        risk = assess(request.action, params)
        if risk.level != "high":
            return True
        title = f"{verb.capitalize()} high-risk action?"
        detail = "\n".join(risk.reasons) or "This action looks high risk."
        answer = confirm_question(self, title, f"{request.action}\n\n{detail}")
        return answer == QMessageBox.StandardButton.Yes
