"""Guided empty state: icon, a short title, one hint, and optional next-step buttons (design system look)."""
from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QPushButton, QVBoxLayout


class EmptyState(QFrame):
    def __init__(self, title: str, hint: str, parent=None, object_name: str = "emptyStateCard",
                 icon: str = "inbox") -> None:
        super().__init__(parent)
        self.setObjectName(object_name)
        self._icon_name = icon
        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 24, 24, 24)
        layout.setSpacing(6)
        layout.addStretch(1)
        self.icon = QLabel()
        self.icon.setObjectName("emptyIcon")
        self.icon.setAlignment(Qt.AlignCenter)
        layout.addWidget(self.icon)
        layout.addSpacing(4)
        self.title = QLabel(title)
        self.title.setObjectName("emptyTitle")
        self.title.setProperty("role", "emptyTitle")
        self.title.setAlignment(Qt.AlignCenter)
        self.hint = QLabel(hint)
        self.hint.setObjectName("emptyHint")
        self.hint.setProperty("role", "emptyBody")
        self.hint.setAlignment(Qt.AlignCenter)
        self.hint.setWordWrap(True)
        layout.addWidget(self.title)
        layout.addWidget(self.hint)
        layout.addSpacing(8)
        self._buttons = QHBoxLayout()
        self._buttons.setSpacing(8)
        self._buttons.addStretch(1)
        layout.addLayout(self._buttons)
        layout.addStretch(2)
        self.set_icon_color(None)

    def set_icon_color(self, color: str | None) -> None:
        from plumbnote_common import qt as pn

        from plumbgate.gui.theme import current_tokens

        self.icon.setPixmap(pn.icon_pixmap(self._icon_name, color or current_tokens().text_muted, 28, 1.5))

    def add_button(self, text: str, object_name: str, callback, *, primary: bool = False) -> QPushButton:
        button = QPushButton(text)
        button.setObjectName(object_name)
        if primary:
            button.setProperty("variant", "primary")
        button.clicked.connect(lambda _checked=False: callback())
        self._buttons.addWidget(button)
        return button

    def finish(self) -> None:
        self._buttons.addStretch(1)
