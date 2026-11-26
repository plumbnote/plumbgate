"""Guided empty state: a short title, one hint, and optional next-step buttons."""
from __future__ import annotations

from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QPushButton, QVBoxLayout


class EmptyState(QFrame):
    def __init__(self, title: str, hint: str, parent=None, object_name: str = "emptyStateCard") -> None:
        super().__init__(parent)
        self.setObjectName(object_name)
        self.setProperty("card", "true")
        layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 12, 16, 12)
        layout.setSpacing(6)
        self.title = QLabel(title)
        self.title.setObjectName("emptyTitle")
        self.title.setStyleSheet("font-weight: 600;")
        self.hint = QLabel(hint)
        self.hint.setObjectName("muted")
        self.hint.setWordWrap(True)
        layout.addWidget(self.title)
        layout.addWidget(self.hint)
        self._buttons = QHBoxLayout()
        self._buttons.setSpacing(8)
        layout.addLayout(self._buttons)

    def add_button(self, text: str, object_name: str, callback, *, primary: bool = False) -> QPushButton:
        button = QPushButton(text)
        button.setObjectName(object_name)
        if primary:
            button.setProperty("role", "primary")
        button.clicked.connect(lambda _checked=False: callback())
        self._buttons.addWidget(button)
        return button

    def finish(self) -> None:
        self._buttons.addStretch(1)
