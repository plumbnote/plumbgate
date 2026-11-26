"""Persist QSplitter layouts in settings.json (restored on start, saved on drag)."""
from __future__ import annotations

from PySide6.QtCore import QByteArray
from PySide6.QtWidgets import QSplitter

from plumbgate.gui.context import GuiContext


def bind_splitter(ctx: GuiContext, splitter: QSplitter, name: str) -> None:
    """Restore ``splitter`` from settings and save it whenever the user moves a handle."""
    splitter.setObjectName(f"splitter_{name}")
    splitter.setChildrenCollapsible(False)
    hex_value = ctx.splitter_state(name)
    if hex_value:
        try:
            splitter.restoreState(QByteArray.fromHex(hex_value.encode("ascii")))
        except Exception:
            pass

    def _save(*_args) -> None:
        ctx.set_splitter_state(name, bytes(splitter.saveState().toHex()).decode("ascii"))

    splitter.splitterMoved.connect(_save)
