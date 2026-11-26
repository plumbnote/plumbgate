"""Command palette (Ctrl+K): fuzzy-filter every app command from the keyboard."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Callable

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QDialog, QLabel, QLineEdit, QListWidget, QListWidgetItem, QVBoxLayout


@dataclass(frozen=True)
class Command:
    """One palette entry. ``shortcut`` is shown for discovery only."""

    id: str
    title: str
    run: Callable[[], None]
    shortcut: str = ""


def matches(query: str, text: str) -> bool:
    """True when every whitespace-separated word of ``query`` is a subsequence of ``text``."""
    haystack = text.lower()
    for word in query.lower().split():
        pos = 0
        for ch in word:
            pos = haystack.find(ch, pos)
            if pos < 0:
                return False
            pos += 1
    return True


def _score(query: str, title: str) -> tuple[int, int]:
    low = title.lower()
    q = query.lower().strip()
    if not q:
        return (0, 0)
    if low.startswith(q):
        return (0, 0)
    if q in low:
        return (1, low.index(q))
    return (2, 0)


class CommandPalette(QDialog):
    """Modal list of commands with a search box. Enter runs the highlighted command."""

    def __init__(self, commands: list[Command], parent=None) -> None:
        super().__init__(parent)
        self.setObjectName("commandPalette")
        self.setWindowTitle("Command Palette")
        self.setModal(True)
        self.setMinimumWidth(480)
        self._commands = list(commands)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(12, 12, 12, 12)
        layout.setSpacing(8)
        self.query = QLineEdit()
        self.query.setObjectName("paletteQuery")
        self.query.setPlaceholderText("Type a command…")
        self.query.setAccessibleName("Command search")
        layout.addWidget(self.query)
        self.results = QListWidget()
        self.results.setObjectName("paletteResults")
        self.results.setAccessibleName("Commands")
        layout.addWidget(self.results, 1)
        self.empty = QLabel("No matching commands")
        self.empty.setObjectName("muted")
        self.empty.hide()
        layout.addWidget(self.empty)
        self.query.textChanged.connect(self._filter)
        self.query.returnPressed.connect(self.run_selected)
        self.results.itemActivated.connect(lambda _item: self.run_selected())
        self.query.installEventFilter(self)
        self._filter("")

    def eventFilter(self, obj, event):  # noqa: N802 (Qt API)
        from PySide6.QtCore import QEvent

        if obj is self.query and event.type() == QEvent.KeyPress:
            key = event.key()
            if key in (Qt.Key_Down, Qt.Key_Up):
                step = 1 if key == Qt.Key_Down else -1
                row = self.results.currentRow() + step
                if 0 <= row < self.results.count():
                    self.results.setCurrentRow(row)
                return True
        return super().eventFilter(obj, event)

    def _filter(self, text: str) -> None:
        self.results.clear()
        hits = [c for c in self._commands if matches(text, c.title)]
        hits.sort(key=lambda c: _score(text, c.title))
        for command in hits:
            label = f"{command.title}    {command.shortcut}" if command.shortcut else command.title
            item = QListWidgetItem(label)
            item.setData(Qt.UserRole, command.id)
            self.results.addItem(item)
        if hits:
            self.results.setCurrentRow(0)
        self.empty.setVisible(not hits)

    def visible_ids(self) -> list[str]:
        return [self.results.item(i).data(Qt.UserRole) for i in range(self.results.count())]

    def run_selected(self) -> bool:
        """Close the palette, then run the highlighted command. Returns False if none."""
        item = self.results.currentItem()
        if item is None:
            return False
        command_id = item.data(Qt.UserRole)
        command = next((c for c in self._commands if c.id == command_id), None)
        if command is None:
            return False
        self.accept()
        command.run()
        return True
