"""Policy Template Gallery: pick a starter policy and load it into Policy Studio."""
from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QDialog,
    QHBoxLayout,
    QLabel,
    QListWidget,
    QListWidgetItem,
    QPlainTextEdit,
    QPushButton,
    QVBoxLayout,
)

from plumbgate.templates import Template, list_templates


class TemplateGallery(QDialog):
    """Modal gallery. ``selected_template`` is set when the user chooses one."""

    def __init__(self, parent=None, templates: list[Template] | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("templateGallery")
        self.setWindowTitle("Policy templates")
        self.setMinimumSize(640, 420)
        self.selected_template: Template | None = None
        self._templates = templates if templates is not None else list_templates()

        root = QVBoxLayout(self)
        intro = QLabel(
            "Start from a ready-made default-deny policy. It opens as an unsaved policy; "
            "nothing is written until you save, and you can undo the load."
        )
        intro.setObjectName("muted")
        intro.setWordWrap(True)
        root.addWidget(intro)

        body = QHBoxLayout()
        self.list = QListWidget()
        self.list.setObjectName("templateList")
        self.list.setAccessibleName("Templates")
        self.list.setMaximumWidth(220)
        for template in self._templates:
            item = QListWidgetItem(template.title)
            item.setData(Qt.UserRole, template.id)
            self.list.addItem(item)
        body.addWidget(self.list)

        right = QVBoxLayout()
        self.description = QLabel()
        self.description.setObjectName("templateDescription")
        self.description.setWordWrap(True)
        self.preview = QPlainTextEdit()
        self.preview.setObjectName("templatePreview")
        self.preview.setReadOnly(True)
        self.preview.setAccessibleName("Template rules")
        right.addWidget(self.description)
        right.addWidget(self.preview, 1)
        body.addLayout(right, 1)
        root.addLayout(body, 1)

        buttons = QHBoxLayout()
        buttons.addStretch(1)
        self.btn_cancel = QPushButton("Cancel")
        self.btn_cancel.setObjectName("btnTemplateCancel")
        self.btn_use = QPushButton("Use template")
        self.btn_use.setObjectName("btnUseTemplate")
        self.btn_use.setProperty("variant", "primary")
        self.btn_use.setDefault(True)
        buttons.addWidget(self.btn_cancel)
        buttons.addWidget(self.btn_use)
        root.addLayout(buttons)

        self.list.currentRowChanged.connect(self._show)
        self.list.itemDoubleClicked.connect(lambda _item: self.use_current())
        self.btn_use.clicked.connect(self.use_current)
        self.btn_cancel.clicked.connect(self.reject)
        if self._templates:
            self.list.setCurrentRow(0)

    def _show(self, row: int) -> None:
        if not 0 <= row < len(self._templates):
            self.description.clear()
            self.preview.clear()
            self.btn_use.setEnabled(False)
            return
        template = self._templates[row]
        self.description.setText(template.description)
        lines = []
        for rule in template.policy["rules"]:
            line = f"{rule['decision']:<17} {rule['action']}"
            if rule.get("match"):
                line += f"  when {rule['match']}"
            if rule.get("reason"):
                line += f"   # {rule['reason']}"
            lines.append(line)
        lines.append(f"{'deny':<17} everything else (default)")
        self.preview.setPlainText("\n".join(lines))
        self.btn_use.setEnabled(True)

    def current_template(self) -> Template | None:
        row = self.list.currentRow()
        return self._templates[row] if 0 <= row < len(self._templates) else None

    def use_current(self) -> None:
        template = self.current_template()
        if template is None:
            return
        self.selected_template = template
        self.accept()
