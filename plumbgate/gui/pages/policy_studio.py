"""Policy Studio: rule builder, JSON editor, simulator, and test runner."""
from __future__ import annotations

import json
import re
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QKeySequence, QShortcut
from PySide6.QtWidgets import (
    QStyledItemDelegate,
    QComboBox,
    QFileDialog,
    QGroupBox,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QPlainTextEdit,
    QPushButton,
    QSplitter,
    QSizePolicy,
    QTableWidget,
    QTableWidgetItem,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from plumbgate.policy import Policy, PolicyError, ValidationIssue, run_cases, validate_policy_dict
from plumbgate.risk import assess

from plumbgate.gui.context import GuiContext
from plumbgate.gui.pages.batch_tab import BatchSimulatorTab
from plumbgate.gui.persist import bind_splitter
from plumbgate.gui.templates_dialog import TemplateGallery
from plumbgate.templates import Template, get_template
from plumbgate.gui.widgets.banner import Banner
from plumbgate.gui.theme import current_tokens
from plumbgate.gui.widgets.empty_state import EmptyState
from plumbgate.gui.widgets.risk_badge import RiskBadge

_DECISIONS = ("allow", "request_approval", "deny")
_ROW_TONE = Qt.UserRole + 1
_HISTORY_LIMIT = 200


def open_template_gallery(parent) -> Template | None:
    """Run the gallery dialog. Tests patch this to pick a template without a modal loop."""
    dialog = TemplateGallery(parent)
    dialog.exec()
    return dialog.selected_template


def open_file_dialog(parent, title: str, start: str, file_filter: str):
    """File dialog wrapper. Tests patch this, not QFileDialog."""
    return QFileDialog.getOpenFileName(parent, title, start, file_filter)


def save_file_dialog(parent, title: str, start: str, file_filter: str):
    """File dialog wrapper. Tests patch this, not QFileDialog."""
    return QFileDialog.getSaveFileName(parent, title, start, file_filter)
_RULE_RE = re.compile(r"rules\[(\d+)\]")


class ToneDelegate(QStyledItemDelegate):
    """Paint pass/fail rows even when a stylesheet owns the table background."""

    def paint(self, painter, option, index) -> None:
        tone = index.data(_ROW_TONE)
        if tone not in {"pass", "fail"}:
            super().paint(painter, option, index)
            return
        t = current_tokens()
        painter.save()
        painter.fillRect(option.rect, QColor(t.success_soft if tone == "pass" else t.danger_soft))
        painter.setPen(QColor(t.success if tone == "pass" else t.danger))
        text = index.data(Qt.DisplayRole) or ""
        painter.drawText(
            option.rect.adjusted(6, 0, -6, 0),
            Qt.AlignVCenter | Qt.AlignLeft,
            str(text),
        )
        painter.restore()


def _button(text: str, object_name: str, tip: str, *, kind: str = "") -> QPushButton:
    button = QPushButton(text)
    button.setObjectName(object_name)
    button.setToolTip(tip)
    if kind:
        button.setProperty("kind", kind)
        if kind == "primary":
            button.setObjectName(object_name)
            button.setStyleSheet("")
            button.setProperty("id", object_name)
        button.setObjectName(object_name)
    return button


class PolicyStudioPage(QWidget):
    """Edit a default-deny policy, simulate a call, and run cases."""

    def __init__(self, ctx: GuiContext, parent=None) -> None:
        super().__init__(parent)
        self.setObjectName("pagePolicyStudio")
        self.ctx = ctx
        self._path: Path | None = None
        self._syncing = False
        self._dirty = False
        self._json_invalid = False
        self._history: list[dict] = []
        self._hist_index = -1
        self._last_kind = ""
        self._gallery_open = False
        self._build()
        self._install_undo_shortcuts()
        self.new_policy()

    def _build(self) -> None:
        root = QVBoxLayout(self)
        root.setContentsMargins(24, 20, 24, 16)
        root.setSpacing(8)

        title = QLabel("Policy Studio")
        title.setObjectName("sectionTitle")
        title.setProperty("role", "pageTitle")
        # The banner sits beside the title: this page is dense, and its reserved slot there costs
        # no extra height while still keeping the toolbar still when a message clears.
        header = QHBoxLayout()
        header.setSpacing(16)
        header.addWidget(title)
        self.banner = Banner()
        header.addWidget(self.banner, 1)
        root.addLayout(header)

        toolbar = QHBoxLayout()
        self.btn_new = _button("New", "btnNew", "Create a policy. Unlisted actions stay deny.")
        self.btn_open = _button("Open", "btnOpen", "Open a policy file (Ctrl+O)")
        self.btn_save = _button("Save", "btnSave", "Save the policy (Ctrl+S)")
        self.btn_save_as = _button("Save as", "btnSaveAs", "Save a copy of the policy")
        self.btn_templates = _button("Templates…", "btnTemplates", "Start from a ready-made policy")
        self.btn_save.setObjectName("btnSave")
        for button in (self.btn_save,):
            button.setProperty("variant", "primary")
        self.policy_picker = QComboBox()
        self.policy_picker.setObjectName("policyPicker")
        self.policy_picker.setToolTip("Policy files in the data directory")
        toolbar.addWidget(self.btn_new)
        toolbar.addWidget(self.btn_open)
        toolbar.addWidget(self.btn_save)
        toolbar.addWidget(self.btn_save_as)
        toolbar.addWidget(self.btn_templates)
        toolbar.addWidget(self.policy_picker, 1)
        root.addLayout(toolbar)

        name_row = QHBoxLayout()
        name_row.addWidget(QLabel("Name"))
        self.policy_name = QLineEdit()
        self.policy_name.setObjectName("policyName")
        self.policy_name.setPlaceholderText("Policy name")
        self.policy_path = QLabel("Unsaved policy")
        self.policy_path.setObjectName("policyPath")
        self.policy_path.setTextInteractionFlags(Qt.TextSelectableByMouse)
        name_row.addWidget(self.policy_name, 1)
        name_row.addWidget(self.policy_path, 2)
        root.addLayout(name_row)

        self.tabs = QTabWidget()
        self.tabs.setObjectName("editorTabs")
        self.tabs.addTab(self._build_rules_tab(), "Rules")
        self.tabs.addTab(self._build_json_tab(), "JSON")
        self.batch_tab = BatchSimulatorTab(self._policy_for_batch, self.ctx.policies_dir)
        self.tabs.addTab(self.batch_tab, "Batch")
        root.addWidget(self.tabs, 5)

        bottom = QSplitter()
        bind_splitter(self.ctx, bottom, "policy_bottom")
        bottom.addWidget(self._build_simulator())
        bottom.addWidget(self._build_runner())
        bottom.setStretchFactor(0, 1)
        bottom.setStretchFactor(1, 1)
        root.addWidget(bottom, 2)

        self.btn_new.clicked.connect(self.new_policy)
        self.btn_open.clicked.connect(self.open_file)
        self.btn_save.clicked.connect(self.save)
        self.btn_save_as.clicked.connect(self.save_as)
        self.btn_templates.clicked.connect(self.browse_templates)
        self.btn_undo.clicked.connect(self.undo)
        self.btn_redo.clicked.connect(self.redo)
        self.policy_picker.currentIndexChanged.connect(self._on_picker)
        self.policy_name.textChanged.connect(self._on_rules_changed)
        self.rule_table.itemChanged.connect(self._on_rules_changed)
        self.raw_json.textChanged.connect(self._on_json_edited)
        self.studio_search.textChanged.connect(self._apply_rule_filter)
        self.btn_add_rule.clicked.connect(self._add_rule_clicked)
        self.btn_remove_rule.clicked.connect(self._remove_rule)
        self.btn_up.clicked.connect(lambda: self._move_rule(-1))
        self.btn_down.clicked.connect(lambda: self._move_rule(1))
        self.validation_list.itemClicked.connect(self._on_issue_clicked)
        self.btn_simulate.clicked.connect(self.simulate)
        self.btn_test_call.clicked.connect(self.send_test_call)
        self.btn_add_case.clicked.connect(lambda: self._add_case())
        self.btn_remove_case.clicked.connect(self._remove_case)
        self.btn_run_cases.clicked.connect(self.run_cases_clicked)
        self.btn_import_cases.clicked.connect(self.import_cases)
        self.btn_export_cases.clicked.connect(self.export_cases)

    def _build_rules_tab(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(0, 8, 0, 0)
        filter_row = QHBoxLayout()
        self.studio_search = QLineEdit()
        self.studio_search.setObjectName("studioSearch")
        self.studio_search.setPlaceholderText("Filter rules (Ctrl+F)")
        self.studio_search.setToolTip("Filter the rule table by action name")
        filter_row.addWidget(self.studio_search)
        layout.addLayout(filter_row)

        self.empty_rules = EmptyState(
            "No rules yet",
            "Unlisted actions are always denied, so an empty policy blocks everything. "
            "Start from a template, or add your first rule.",
            object_name="rulesEmpty",
            icon="scroll-text",
        )
        self.empty_rules.add_button("Browse templates…", "btnEmptyTemplates", self.browse_templates, primary=True)
        self.empty_rules.add_button("Add first rule", "btnEmptyAddRule", self._add_rule_clicked)
        self.empty_rules.finish()
        layout.addWidget(self.empty_rules)

        self.rule_table = QTableWidget(0, 4)
        self.rule_table.setObjectName("ruleTable")
        self.rule_table.setHorizontalHeaderLabels(["Action", "Decision", "Reason", "Match (JSON)"])
        self.rule_table.horizontalHeader().setStretchLastSection(True)
        self.rule_table.horizontalHeader().setSectionResizeMode(2, QHeaderView.Stretch)  # Reason shares the spare width
        self.rule_table.setSelectionBehavior(QTableWidget.SelectRows)
        self.rule_table.setSelectionMode(QTableWidget.SingleSelection)
        self.rule_table.verticalHeader().setVisible(False)
        self.rule_table.verticalHeader().setDefaultSectionSize(36)  # room for the decision combo
        self.rule_table.horizontalHeader().setDefaultAlignment(Qt.AlignLeft | Qt.AlignVCenter)
        self.rule_table.setMinimumHeight(156)
        self.rule_table.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        self.rule_table.setColumnWidth(0, 180)
        self.rule_table.setColumnWidth(1, 168)
        layout.addWidget(self.rule_table, 1)

        buttons = QHBoxLayout()
        self.btn_add_rule = _button("Add rule", "btnAddRule", "Add a rule")
        self.btn_remove_rule = _button("Remove", "btnRemoveRule", "Remove the selected rule")
        self.btn_up = _button("Up", "btnUp", "Move the selected rule up")
        self.btn_down = _button("Down", "btnDown", "Move the selected rule down")
        self.btn_undo = _button("Undo", "btnUndo", "Undo the last rule edit (Ctrl+Z)")
        self.btn_redo = _button("Redo", "btnRedo", "Redo (Ctrl+Y)")
        for button in (self.btn_add_rule, self.btn_remove_rule, self.btn_up, self.btn_down, self.btn_undo, self.btn_redo):
            buttons.addWidget(button)
        buttons.addStretch(1)
        layout.addLayout(buttons)

        self.default_row = QLabel("default: deny — unlisted actions")
        self.default_row.setObjectName("defaultRow")
        self.default_row.setToolTip("Default-deny is a hard invariant and cannot be edited")
        layout.addWidget(self.default_row)

        layout.addWidget(QLabel("Validation"))
        self.validation_list = QListWidget()
        self.validation_list.setObjectName("validationList")
        self.validation_list.setToolTip("Click an issue to select the matching rule")
        self.validation_list.setFixedHeight(72)
        self.validation_list.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        layout.addWidget(self.validation_list)
        return page

    def _build_json_tab(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(0, 8, 0, 0)
        hint = QLabel("Edits here sync back to the rule table. Invalid JSON is kept and reported.")
        hint.setObjectName("muted")
        hint.setWordWrap(True)
        layout.addWidget(hint)
        self.raw_json = QPlainTextEdit()
        self.raw_json.setObjectName("rawJson")
        self.raw_json.setPlaceholderText('{"name": "untitled", "default": "deny", "rules": []}')
        layout.addWidget(self.raw_json, 1)
        return page

    def _build_simulator(self) -> QGroupBox:
        box = QGroupBox("Simulator (dry run: nothing is executed or audited)")
        layout = QVBoxLayout(box)
        self.sim_action = QLineEdit()
        self.sim_action.setObjectName("simAction")
        self.sim_action.setPlaceholderText("Action name")
        self.sim_action.setToolTip("Action to evaluate against the open policy")
        self.sim_params = QPlainTextEdit()
        self.sim_params.setObjectName("simParams")
        self.sim_params.setPlaceholderText('{"amount": 10}')
        self.sim_params.setPlainText("{}")
        self.sim_params.setToolTip("Params as a JSON object")
        self.sim_params.setMaximumHeight(72)
        self.btn_simulate = _button("Simulate", "btnSimulate", "Evaluate this action immediately")
        self.btn_test_call = _button(
            "Send as test call", "btnSendTestCall",
            "Send this action through the real gate: a request_approval call waits in the Approval "
            "Queue and every decision is audited. Nothing runs; the call is marked test_call.",
        )
        sim_buttons = QHBoxLayout()
        sim_buttons.addWidget(self.btn_simulate, 1)
        sim_buttons.addWidget(self.btn_test_call)
        result = QHBoxLayout()
        self.sim_decision = QLabel("—")
        self.sim_decision.setObjectName("simDecision")
        self.sim_rule = QLabel("—")
        self.sim_rule.setObjectName("simRule")
        self.sim_risk = RiskBadge(object_name="simRisk")
        result.addWidget(QLabel("Decision"))
        result.addWidget(self.sim_decision)
        result.addWidget(QLabel("Risk"))
        result.addWidget(self.sim_risk)
        result.addStretch(1)
        # The matched rule gets its own wrapping row: a long result must never widen the panel
        # (the splitter then moved "Send as test call" out from under the next click).
        self.sim_rule.setWordWrap(True)
        matched = QHBoxLayout()
        matched_label = QLabel("Matched")
        matched_label.setAlignment(Qt.AlignLeft | Qt.AlignTop)
        matched.addWidget(matched_label)
        matched.addWidget(self.sim_rule, 1)
        self.sim_reason = QLabel("Run the simulator to see the reason.")
        self.sim_reason.setObjectName("simReason")
        self.sim_reason.setWordWrap(True)
        layout.addWidget(self.sim_action)
        layout.addWidget(self.sim_params, 1)
        layout.addLayout(sim_buttons)
        layout.addLayout(result)
        layout.addLayout(matched)
        layout.addWidget(self.sim_reason)
        return box

    def _build_runner(self) -> QGroupBox:
        box = QGroupBox("Test runner")
        layout = QVBoxLayout(box)
        self.case_table = QTableWidget(0, 4)
        self.case_table.setObjectName("caseTable")
        self.case_table.setHorizontalHeaderLabels(["Action", "Params", "Expect", "Result"])
        self.case_table.horizontalHeader().setStretchLastSection(True)
        self.case_table.setSelectionBehavior(QTableWidget.SelectRows)
        self.case_table.verticalHeader().setVisible(False)
        self.case_table.verticalHeader().setDefaultSectionSize(32)  # room for the expect combo
        self.case_table.horizontalHeader().setDefaultAlignment(Qt.AlignLeft | Qt.AlignVCenter)
        self.case_table.setItemDelegate(ToneDelegate(self.case_table))
        layout.addWidget(self.case_table, 1)
        buttons = QHBoxLayout()
        self.btn_add_case = _button("Add case", "btnAddCase", "Add a test case")
        self.btn_remove_case = _button("Remove", "btnRemoveCase", "Remove the selected case")
        self.btn_run_cases = _button("Run all", "btnRunCases", "Run every case against the open policy")
        self.btn_import_cases = _button("Import", "btnImportCases", "Import a *.tests.json file")
        self.btn_export_cases = _button("Export", "btnExportCases", "Export cases as *.tests.json")
        for button in (
            self.btn_add_case,
            self.btn_remove_case,
            self.btn_run_cases,
            self.btn_import_cases,
            self.btn_export_cases,
        ):
            buttons.addWidget(button)
        layout.addLayout(buttons)
        self.case_summary = QLabel("No cases run yet.")
        self.case_summary.setObjectName("caseSummary")
        layout.addWidget(self.case_summary)
        return box

    def new_policy(self) -> None:
        self._path = None
        self._apply_dict({"name": "untitled", "default": "deny", "rules": []}, rewrite_json=True)
        self._dirty = False
        self._json_invalid = False
        self.banner.clear_message()
        self._set_path_label()
        self._reload_picker()
        self._reset_history()

    def open_file(self) -> None:
        start = str(self.ctx.policies_dir())
        path, _selected = open_file_dialog(self, "Open policy", start, "JSON (*.json)")
        if path:
            self.load_path(Path(path))

    def save(self) -> bool:
        if self._json_invalid or validate_policy_dict(self.policy_dict()):
            self._focus_validation()
            self.banner.show_warning("Fix the validation issues before saving.")
            return False
        if self._path is None:
            return self.save_as()
        return self._write(self._path)

    def save_as(self) -> bool:
        if self._json_invalid or validate_policy_dict(self.policy_dict()):
            self._focus_validation()
            self.banner.show_warning("Fix the validation issues before saving.")
            return False
        suggested = self.ctx.policies_dir() / f"{self.policy_name.text().strip() or 'policy'}.json"
        path, _selected = save_file_dialog(
            self, "Save policy", str(suggested), "JSON (*.json)"
        )
        if not path:
            return False
        target = Path(path)
        if target.suffix.lower() != ".json":
            target = target.with_suffix(".json")
        return self._write(target)

    def refresh(self) -> None:
        self._reload_picker()
        if self._path is not None and self._path.exists() and not self._dirty:
            self.load_path(self._path)

    def focus_search(self) -> None:
        self.tabs.setCurrentIndex(0)
        self.studio_search.setFocus()
        self.studio_search.selectAll()

    def load_path(self, path: Path) -> None:
        try:
            text = path.read_text(encoding="utf-8")
            data = json.loads(text)
            policy = Policy.from_dict(data, source=str(path))
        except (OSError, json.JSONDecodeError, PolicyError) as exc:
            self.banner.show_warning(f"Could not open {path.name}: {exc}")
            self._show_issues([ValidationIssue(path="$.", message=str(exc))])
            return
        self._path = path
        self._apply_dict(policy.to_dict(), rewrite_json=True)
        self._dirty = False
        self._json_invalid = False
        self.banner.clear_message()
        self._set_path_label()
        self._reload_picker()
        self._reset_history()

    def policy_dict(self) -> dict:
        if self.tabs.currentWidget() is not None and self.tabs.currentIndex() == 1:
            try:
                data = json.loads(self.raw_json.toPlainText())
            except json.JSONDecodeError:
                return self._dict_from_table()
            if isinstance(data, dict):
                return data
        return self._dict_from_table()

    def send_test_call(self) -> None:
        """Send the simulator's action through a real gate (queue + audit), not a fake row."""
        from plumbgate.gui.test_call import send_test_call

        call = self._sim_call()
        if call is None:
            return
        action, params, policy = call
        self.simulate()
        try:
            result = send_test_call(self.ctx, policy, action, params)
        except Exception as exc:  # e.g. the queue or audit file cannot be written
            self.banner.show_warning(f"Could not send the test call: {exc}")
            return
        self.banner.show_info(result.summary())

    def simulate(self) -> None:
        call = self._sim_call()
        if call is None:
            return
        action, params, policy = call
        decision = policy.evaluate(action, params)
        risk = assess(action, params)
        self.sim_decision.setText(decision.decision)
        self.sim_reason.setText(decision.reason or "—")
        if decision.rule_index is None:
            self.sim_rule.setText("default deny")
        else:  # 1-based, like the rule table rows people count
            matched = policy.rules[decision.rule_index]
            self.sim_rule.setText(f"rule {decision.rule_index + 1} ({matched.get('action', '?')})")
        self.sim_risk.set_risk(risk.level, risk.reasons)

    def _sim_call(self):
        """The simulator's (action, params, policy), or None after showing what is wrong."""
        action = self.sim_action.text().strip()
        raw = self.sim_params.toPlainText().strip() or "{}"
        try:
            params = json.loads(raw)
        except json.JSONDecodeError as exc:
            self.sim_decision.setText("—")
            self.sim_rule.setText("—")
            self.sim_reason.setText(f"Params are not valid JSON: {exc.msg}")
            self.sim_risk.set_risk("low", [])
            return None
        if not isinstance(params, dict):
            self.sim_decision.setText("—")
            self.sim_reason.setText("Params must be a JSON object.")
            return None
        if not action:
            self.sim_decision.setText("—")
            self.sim_reason.setText("Action is required.")
            return None
        try:
            policy = Policy.from_dict(self.policy_dict(), source="simulator")
        except PolicyError as exc:
            self.sim_decision.setText("—")
            self.sim_rule.setText("—")
            self.sim_reason.setText(str(exc))
            return None
        return action, params, policy

    def run_cases_clicked(self) -> None:
        raw_cases: list[dict] = []
        row_errors: dict[int, str] = {}
        for row in range(self.case_table.rowCount()):
            action_item = self.case_table.item(row, 0)
            params_item = self.case_table.item(row, 1)
            action = action_item.text().strip() if action_item else ""
            params_text = params_item.text().strip() if params_item else ""
            combo = self.case_table.cellWidget(row, 2)
            expect = combo.currentText() if isinstance(combo, QComboBox) else "deny"
            if not action:
                row_errors[row] = "missing action"
                continue
            params = None
            if params_text:
                try:
                    params = json.loads(params_text)
                except json.JSONDecodeError:
                    row_errors[row] = "invalid params JSON"
                    continue
                if not isinstance(params, dict):
                    row_errors[row] = "params must be an object"
                    continue
            case = {"action": action, "expect": expect}
            if params is not None:
                case["params"] = params
            raw_cases.append(case)
            row_errors[row] = ""

        ordered_rows = [row for row in range(self.case_table.rowCount()) if row_errors.get(row) == ""]
        cases = []
        for row in ordered_rows:
            action_item = self.case_table.item(row, 0)
            params_item = self.case_table.item(row, 1)
            combo = self.case_table.cellWidget(row, 2)
            action = action_item.text().strip() if action_item else ""
            params_text = params_item.text().strip() if params_item else ""
            expect = combo.currentText() if isinstance(combo, QComboBox) else "deny"
            case = {"action": action, "expect": expect}
            if params_text:
                case["params"] = json.loads(params_text)
            cases.append(case)

        results = []
        try:
            policy = Policy.from_dict(self.policy_dict(), source="test runner")
            if cases:
                results = run_cases(policy, cases, source="test runner")
        except PolicyError as exc:
            self.case_summary.setText(str(exc))
            self.banner.show_warning(str(exc))
            return

        result_by_row = {row: result for row, result in zip(ordered_rows, results)}
        passed = 0
        failed = 0
        for row in range(self.case_table.rowCount()):
            error = row_errors.get(row) or ""
            if error:
                self._paint_result(row, False, error)
                failed += 1
                continue
            result = result_by_row.get(row)
            if result is None:
                continue
            self._paint_result(row, result.passed, "PASS" if result.passed else "FAIL")
            if result.passed:
                passed += 1
            else:
                failed += 1
        self.case_summary.setText(f"{passed} passed, {failed} failed")
        self.banner.clear_message()

    def import_cases(self) -> None:
        start = str(self.ctx.policies_dir())
        path, _selected = open_file_dialog(
            self, "Import cases", start, "JSON (*.json *.tests.json)"
        )
        if not path:
            return
        try:
            data = json.loads(Path(path).read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            self.banner.show_warning(f"Could not import cases: {exc}")
            return
        cases = data.get("cases") if isinstance(data, dict) else None
        if not isinstance(cases, list):
            self.banner.show_warning("Test file has no cases list.")
            return
        self.case_table.setRowCount(0)
        for case in cases:
            if not isinstance(case, dict):
                continue
            self._add_case(
                str(case.get("action") or ""),
                case.get("params") if isinstance(case.get("params"), dict) else None,
                str(case.get("expect") or "deny"),
            )
        self.case_summary.setText(f"Imported {self.case_table.rowCount()} cases.")
        self.banner.clear_message()

    def export_cases(self) -> None:
        suggested = self.ctx.policies_dir() / f"{self._policy_filename()}.tests.json"
        path, _selected = save_file_dialog(
            self, "Export cases", str(suggested), "JSON (*.json *.tests.json)"
        )
        if not path:
            return
        cases = []
        for row in range(self.case_table.rowCount()):
            action_item = self.case_table.item(row, 0)
            params_item = self.case_table.item(row, 1)
            combo = self.case_table.cellWidget(row, 2)
            action = action_item.text().strip() if action_item else ""
            params_text = params_item.text().strip() if params_item else ""
            expect = combo.currentText() if isinstance(combo, QComboBox) else "deny"
            case: dict = {"action": action, "expect": expect}
            if params_text:
                try:
                    params = json.loads(params_text)
                except json.JSONDecodeError:
                    self.banner.show_warning(f"Case {row + 1} params are not valid JSON.")
                    return
                if params is not None:
                    case["params"] = params
            cases.append(case)
        payload = {"policy": self._policy_filename(), "cases": cases}
        try:
            Path(path).write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
        except OSError as exc:
            self.banner.show_warning(f"Could not export cases: {exc}")
            return
        self.banner.show_info(f"Exported {len(cases)} cases.")

    def _write(self, path: Path) -> bool:
        try:
            policy = Policy.from_dict(self.policy_dict(), source=str(path))
            policy.save(path)
        except (PolicyError, OSError) as exc:
            self.banner.show_warning(str(exc))
            return False
        self._path = path
        self._dirty = False
        self._set_path_label()
        self._reload_picker()
        self.banner.show_info(f"Saved {path.name}.")
        return True

    def _policy_filename(self) -> str:
        if self._path is not None:
            return self._path.name
        name = self.policy_name.text().strip() or "policy"
        return f"{name}.json"

    def _set_path_label(self) -> None:
        self.policy_path.setText(str(self._path) if self._path else "Unsaved policy")

    def _reload_picker(self) -> None:
        self.policy_picker.blockSignals(True)
        self.policy_picker.clear()
        self.policy_picker.addItem("Policies in data dir…", "")
        current = str(self._path) if self._path else ""
        selected = 0
        for index, path in enumerate(sorted(self.ctx.policies_dir().glob("*.json")), start=1):
            self.policy_picker.addItem(path.name, str(path))
            if str(path) == current:
                selected = index
        self.policy_picker.setCurrentIndex(selected)
        self.policy_picker.blockSignals(False)

    def _on_picker(self) -> None:
        value = self.policy_picker.currentData()
        if not value:
            return
        path = Path(str(value))
        if self._path is not None and path == self._path:
            return
        self.load_path(path)

    def _dict_from_table(self) -> dict:
        rules = []
        for row in range(self.rule_table.rowCount()):
            action_item = self.rule_table.item(row, 0)
            reason_item = self.rule_table.item(row, 2)
            match_item = self.rule_table.item(row, 3)
            combo = self.rule_table.cellWidget(row, 1)
            action = action_item.text().strip() if action_item else ""
            reason = reason_item.text() if reason_item else ""
            match_text = match_item.text().strip() if match_item else ""
            decision = combo.currentText() if isinstance(combo, QComboBox) else "deny"
            rule: dict = {"action": action, "decision": decision}
            schema = action_item.data(Qt.UserRole) if action_item else None
            if schema is not None:
                rule["params"] = schema  # parameter constraints are edited in the JSON tab
            if reason:
                rule["reason"] = reason
            if match_text:
                try:
                    rule["match"] = json.loads(match_text)
                except json.JSONDecodeError:
                    rule["match"] = match_text
            rules.append(rule)
        return {
            "name": self.policy_name.text(),
            "default": "deny",
            "rules": rules,
        }

    def _apply_dict(self, data: dict, *, rewrite_json: bool) -> None:
        self._syncing = True
        try:
            self.policy_name.setText(str(data.get("name") or ""))
            self._fill_rules(data.get("rules") if isinstance(data.get("rules"), list) else [])
            if rewrite_json:
                shown = data if isinstance(data, dict) else {}
                self.raw_json.setPlainText(json.dumps(shown, indent=2))
            self._refresh_validation(data if isinstance(data, dict) else {})
        finally:
            self._syncing = False
        self._update_empty()

    def _fill_rules(self, rules: list) -> None:
        self.rule_table.blockSignals(True)
        self.rule_table.setRowCount(0)
        for rule in rules:
            if not isinstance(rule, dict):
                continue
            self._append_rule(rule)
        self.rule_table.blockSignals(False)

    def _append_rule(self, rule: dict) -> None:
        row = self.rule_table.rowCount()
        self.rule_table.insertRow(row)
        action_item = QTableWidgetItem(str(rule.get("action") or ""))
        if rule.get("params") is not None:
            action_item.setData(Qt.UserRole, rule["params"])
            action_item.setToolTip("Has parameter constraints (see the JSON tab)")
        self.rule_table.setItem(row, 0, action_item)
        combo = QComboBox()
        combo.addItems(list(_DECISIONS))
        decision = str(rule.get("decision") or "deny")
        if decision not in _DECISIONS:
            combo.addItem(decision)
        combo.setCurrentText(decision)
        combo.currentTextChanged.connect(self._on_rules_changed)
        self._paint_decision(combo)
        combo.currentTextChanged.connect(lambda _text, box=combo: self._paint_decision(box))
        self.rule_table.setCellWidget(row, 1, combo)
        self.rule_table.setItem(row, 2, QTableWidgetItem(str(rule.get("reason") or "")))
        match = rule.get("match")
        match_text = ""
        if isinstance(match, dict):
            match_text = json.dumps(match, separators=(",", ":"))
        elif isinstance(match, str):
            match_text = match
        self.rule_table.setItem(row, 3, QTableWidgetItem(match_text))

    def _paint_decision(self, combo: QComboBox) -> None:
        combo.setProperty("decision", combo.currentText())  # tinted by the theme (QComboBox[decision=...])
        combo.style().unpolish(combo)
        combo.style().polish(combo)

    def _on_rules_changed(self, *_args) -> None:
        if self._syncing:
            return
        self._dirty = True
        self._json_invalid = False
        payload = self._dict_from_table()
        self._syncing = True
        try:
            self.raw_json.setPlainText(json.dumps(payload, indent=2))
            self._refresh_validation(payload)
        finally:
            self._syncing = False
        self._update_empty()
        self._record("name" if self.sender() is self.policy_name else "rules")
        self.batch_tab.on_policy_changed()

    def _on_json_edited(self) -> None:
        if self._syncing:
            return
        self._dirty = True
        text = self.raw_json.toPlainText()
        try:
            data = json.loads(text)
        except json.JSONDecodeError as exc:
            self._json_invalid = True
            self._show_issues([ValidationIssue(path="$.", message=f"Invalid JSON: {exc.msg}")])
            return
        self._json_invalid = False
        if not isinstance(data, dict):
            self._show_issues([ValidationIssue(path="$", message="policy must be a JSON object")])
            return
        self._syncing = True
        try:
            self.policy_name.setText(str(data.get("name") or ""))
            self._fill_rules(data.get("rules") if isinstance(data.get("rules"), list) else [])
            self._refresh_validation(data)
        finally:
            self._syncing = False
        self._update_empty()
        self._record("json")
        self.batch_tab.on_policy_changed()

    def _refresh_validation(self, data: dict) -> None:
        issues = list(validate_policy_dict(data))
        if self._json_invalid:
            return
        self._show_issues(issues)

    def _show_issues(self, issues: list[ValidationIssue]) -> None:
        self.validation_list.clear()
        if not issues:
            self.validation_list.addItem("No issues.")
            return
        for issue in issues:
            item = QListWidgetItem(f"{issue.path}: {issue.message}")
            item.setData(Qt.UserRole, issue.path)
            self.validation_list.addItem(item)

    def _on_issue_clicked(self, item: QListWidgetItem) -> None:
        path = str(item.data(Qt.UserRole) or "")
        match = _RULE_RE.search(path)
        self.tabs.setCurrentIndex(0)
        if not match:
            return
        row = int(match.group(1))
        if 0 <= row < self.rule_table.rowCount():
            self.rule_table.selectRow(row)
            self.rule_table.setFocus()

    def _focus_validation(self) -> None:
        self.tabs.setCurrentIndex(0)
        self.validation_list.setFocus()

    def _apply_rule_filter(self) -> None:
        query = self.studio_search.text().strip().lower()
        for row in range(self.rule_table.rowCount()):
            item = self.rule_table.item(row, 0)
            action = item.text().lower() if item else ""
            self.rule_table.setRowHidden(row, bool(query) and query not in action)

    def _add_rule_clicked(self) -> None:
        self._syncing = True
        try:
            self._append_rule({"action": "", "decision": "deny"})
        finally:
            self._syncing = False
        self.rule_table.selectRow(self.rule_table.rowCount() - 1)
        self._on_rules_changed()

    def _remove_rule(self) -> None:
        row = self.rule_table.currentRow()
        if row < 0:
            return
        self.rule_table.removeRow(row)
        self._on_rules_changed()

    def _move_rule(self, delta: int) -> None:
        row = self.rule_table.currentRow()
        if row < 0:
            return
        target = row + delta
        if target < 0 or target >= self.rule_table.rowCount():
            return
        rules = self._dict_from_table()["rules"]
        rules[row], rules[target] = rules[target], rules[row]
        self._syncing = True
        try:
            self._fill_rules(rules)
        finally:
            self._syncing = False
        self.rule_table.selectRow(target)
        self._on_rules_changed()

    # -- templates, empty state, undo/redo -----------------------------------------

    def _policy_for_batch(self) -> Policy:
        return Policy.from_dict(self.policy_dict(), source="<studio>")

    def _update_empty(self) -> None:
        self.empty_rules.setVisible(self.rule_table.rowCount() == 0)

    def browse_templates(self) -> None:
        # A second click queued behind the modal gallery used to open another one right after
        # "Use template", which looked like the dialog stayed open and took the next keystrokes.
        if self._gallery_open:
            return
        self._gallery_open = True
        try:
            template = open_template_gallery(self)
        finally:
            self._gallery_open = False
        if template is not None:
            self.apply_template(template.id)

    def apply_template(self, template_id: str) -> None:
        """Load a template as an unsaved policy (undoable) and fill the test cases."""
        template = get_template(template_id)
        data = template.policy_copy()
        self._path = None
        self._json_invalid = False
        self._apply_dict(data, rewrite_json=True)
        self.case_table.setRowCount(0)
        for case in template.cases_copy():
            self._add_case(case["action"], case.get("params"), case["expect"])
        self.case_summary.setText("No cases run yet.")
        self._dirty = True
        self.banner.show_info(f"Loaded the {template.title} template. Save it to keep it.")
        self._set_path_label()
        self._record("template")
        self.batch_tab.on_policy_changed()

    def _install_undo_shortcuts(self) -> None:
        self._shortcuts = []
        for keys, handler in (("Ctrl+Z", self.undo), ("Ctrl+Y", self.redo), ("Ctrl+Shift+Z", self.redo)):
            shortcut = QShortcut(QKeySequence(keys), self)
            shortcut.setContext(Qt.WidgetWithChildrenShortcut)
            shortcut.activated.connect(handler)
            self._shortcuts.append(shortcut)

    def _reset_history(self) -> None:
        self._history = [self._dict_from_table()]
        self._hist_index = 0
        self._last_kind = ""
        self._update_undo_buttons()

    def _record(self, kind: str) -> None:
        """Push the current state. Consecutive keystrokes of one kind collapse to one step."""
        if not self._history:
            self._reset_history()
            return
        snapshot = self._dict_from_table()
        if snapshot == self._history[self._hist_index]:
            return
        coalesce = kind in ("name", "json") and kind == self._last_kind and self._hist_index > 0
        del self._history[self._hist_index + 1:]
        if coalesce:
            self._history[self._hist_index] = snapshot
        else:
            self._history.append(snapshot)
            if len(self._history) > _HISTORY_LIMIT:
                del self._history[0]
            self._hist_index = len(self._history) - 1
        self._last_kind = kind
        self._update_undo_buttons()

    def can_undo(self) -> bool:
        return self._hist_index > 0

    def can_redo(self) -> bool:
        return 0 <= self._hist_index < len(self._history) - 1

    def undo(self) -> None:
        if self.can_undo():
            self._hist_index -= 1
            self._restore(self._history[self._hist_index])

    def redo(self) -> None:
        if self.can_redo():
            self._hist_index += 1
            self._restore(self._history[self._hist_index])

    def _restore(self, snapshot: dict) -> None:
        import copy

        data = copy.deepcopy(snapshot)
        self._json_invalid = False
        self._last_kind = ""
        self._syncing = True
        try:
            self.policy_name.setText(str(data.get("name") or ""))
            self._fill_rules(data.get("rules") or [])
            self.raw_json.setPlainText(json.dumps(data, indent=2))
            self._refresh_validation(data)
        finally:
            self._syncing = False
        self._dirty = True
        self._update_empty()
        self._apply_rule_filter()
        self._update_undo_buttons()
        self.batch_tab.on_policy_changed()

    def _update_undo_buttons(self) -> None:
        self.btn_undo.setEnabled(self.can_undo())
        self.btn_redo.setEnabled(self.can_redo())

    def _add_case(self, action: str = "", params: dict | None = None, expect: str = "deny") -> None:
        row = self.case_table.rowCount()
        self.case_table.insertRow(row)
        self.case_table.setItem(row, 0, QTableWidgetItem(action))
        params_text = "{}" if params is None else json.dumps(params, separators=(",", ":"))
        self.case_table.setItem(row, 1, QTableWidgetItem(params_text))
        combo = QComboBox()
        combo.addItems(list(_DECISIONS))
        if expect not in _DECISIONS:
            combo.addItem(expect)
        combo.setCurrentText(expect if expect in _DECISIONS or expect else "deny")
        self.case_table.setCellWidget(row, 2, combo)
        self.case_table.setItem(row, 3, QTableWidgetItem(""))

    def _remove_case(self) -> None:
        row = self.case_table.currentRow()
        if row >= 0:
            self.case_table.removeRow(row)

    def _paint_result(self, row: int, passed: bool, text: str) -> None:
        t = current_tokens()
        color = QColor(t.success_soft if passed else t.danger_soft)
        ink = QColor(t.success if passed else t.danger)
        item = self.case_table.item(row, 3)
        if item is None:
            item = QTableWidgetItem()
            self.case_table.setItem(row, 3, item)
        item.setText(text)
        item.setData(_ROW_TONE, "pass" if passed else "fail")
        item.setBackground(color)
        item.setForeground(ink)
        for column in range(3):
            other = self.case_table.item(row, column)
            if other is None:
                continue
            other.setData(_ROW_TONE, "pass" if passed else "fail")
            other.setBackground(color)
            other.setForeground(ink)
        self.case_table.viewport().update()
