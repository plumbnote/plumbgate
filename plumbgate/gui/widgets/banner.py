"""Inline status banner. Pages use this instead of error dialogs.

The banner is always exactly one line tall, shown or hidden, so the controls under it never move
(a click aimed at Save used to land on the wrong spot when a message appeared, wrapped or cleared).
A message longer than the line is elided with "…"; the full text is in the tooltip and ``text()``.
"""
from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QLabel, QSizePolicy


class Banner(QLabel):
    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.setObjectName("banner")
        self.setWordWrap(False)
        self.setTextFormat(Qt.PlainText)  # messages can quote file contents and request data
        self.setProperty("level", "info")
        self.setProperty("banner", True)  # shared design-system banner: soft tint, 1px tone border
        self.setProperty("tone", "info")
        self._message = ""
        super().setText("Ag")
        self.ensurePolished()
        self.setFixedHeight(self.sizeHint().height())
        super().setText("")
        # Ignored width: a long message never widens the page; it is elided instead.
        policy = QSizePolicy(QSizePolicy.Ignored, QSizePolicy.Fixed)
        policy.setRetainSizeWhenHidden(True)
        self.setSizePolicy(policy)
        self.hide()

    def text(self) -> str:  # noqa: D102 - the full message, not the elided line on screen
        return self._message

    def show_warning(self, text: str) -> None:
        self._show(text, "warn")

    def show_info(self, text: str) -> None:
        self._show(text, "info")

    def clear_message(self) -> None:
        self._message = ""
        super().setText("")
        self.setToolTip("")
        self.hide()

    def _show(self, text: str, level: str) -> None:
        self.setProperty("level", level)
        self.setProperty("tone", "warning" if level == "warn" else "info")
        self._message = text
        self.setToolTip(text)
        self.setVisible(True)
        self._repolish()
        self._elide()

    def resizeEvent(self, event) -> None:  # noqa: N802 (Qt API)
        super().resizeEvent(event)
        self._elide()

    def _elide(self) -> None:
        width = max(0, self.contentsRect().width() - 2 * self.margin())  # stylesheet padding included
        shown = self.fontMetrics().elidedText(" ".join(self._message.split()), Qt.ElideRight, width)
        if super().text() != shown:
            super().setText(shown)

    def _repolish(self) -> None:
        style = self.style()
        style.unpolish(self)
        style.polish(self)
        self.update()
