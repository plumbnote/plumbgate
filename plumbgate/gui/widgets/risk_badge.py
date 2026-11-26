"""Coloured low / medium / high risk chip."""
from __future__ import annotations

from PySide6.QtWidgets import QLabel


class RiskBadge(QLabel):
    def __init__(self, parent=None, object_name: str = "riskBadge") -> None:
        super().__init__(parent)
        self.setObjectName(object_name)
        self.set_risk("low", [])

    def set_risk(self, level: str, reasons: list[str] | None = None) -> None:
        cleaned = level if level in {"low", "medium", "high"} else "low"
        self.setText(cleaned)
        self.setProperty("risk", cleaned)
        tooltip = "\n".join(reasons or [])
        self.setToolTip(tooltip or "No elevated risk signals")
        style = self.style()
        style.unpolish(self)
        style.polish(self)
        self.update()
