"""Inline status banner. Pages use this instead of error dialogs."""
from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QLabel, QSizePolicy


class Banner(QLabel):
    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.setObjectName("banner")
        self.setWordWrap(True)
        self.setTextFormat(Qt.PlainText)  # messages can quote file contents and request data
        self.setProperty("level", "info")
        self.setProperty("banner", True)  # shared design-system banner: soft tint, 1px tone border
        self.setProperty("tone", "info")
        # Keep a one-line slot while hidden, so the controls under it never jump when a message
        # clears (a click aimed at Save used to land on the wrong spot).
        self.setText("Ag")
        self.ensurePolished()
        self.setMinimumHeight(self.sizeHint().height())
        self.setText("")
        policy = self.sizePolicy()
        policy.setRetainSizeWhenHidden(True)
        self.setSizePolicy(policy)
        self.hide()

    def show_warning(self, text: str) -> None:
        self._show(text, "warn")

    def show_info(self, text: str) -> None:
        self._show(text, "info")

    def clear_message(self) -> None:
        self.setText("")
        self.hide()

    def _show(self, text: str, level: str) -> None:
        self.setProperty("level", level)
        self.setProperty("tone", "warning" if level == "warn" else "info")
        self.setText(text)
        self.setVisible(True)
        self._repolish()

    def _repolish(self) -> None:
        style = self.style()
        style.unpolish(self)
        style.polish(self)
        self.update()
