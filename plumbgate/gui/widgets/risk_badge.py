"""Low / medium / high risk chip: a shared design-system badge (soft tint, coloured text)."""
from __future__ import annotations

import html

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QLabel


def plain_tooltip(text: str) -> str:
    """Tooltip markup that shows ``text`` literally: Qt renders tooltips as rich text when they look like HTML."""
    return "<qt>" + html.escape(text).replace(chr(10), "<br>") + "</qt>"


_TONES = {"low": "neutral", "medium": "warning", "high": "danger"}  # red only for what is wrong now


class RiskBadge(QLabel):
    def __init__(self, parent=None, object_name: str = "riskBadge") -> None:
        super().__init__(parent)
        self.setObjectName(object_name)
        self.setTextFormat(Qt.PlainText)
        self.set_risk("low", [])

    def set_risk(self, level: str, reasons: list[str] | None = None) -> None:
        cleaned = level if level in {"low", "medium", "high"} else "low"
        self.setText(cleaned)
        self.setProperty("risk", cleaned)
        self.setProperty("badge", True)
        self.setProperty("badgeTone", _TONES[cleaned])
        tooltip = "\n".join(reasons or [])
        self.setToolTip(plain_tooltip(tooltip or "No elevated risk signals"))  # reasons quote agent params
        style = self.style()
        style.unpolish(self)
        style.polish(self)
        self.update()
