"""Programmatic icons. No network assets."""
from __future__ import annotations

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QIcon, QPainter, QPen, QPixmap


def _canvas(size: int) -> tuple[QPixmap, QPainter]:
    pixmap = QPixmap(size, size)
    pixmap.fill(Qt.transparent)
    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.Antialiasing, True)
    return pixmap, painter


def _app_pixmap(size: int) -> QPixmap:
    pixmap, painter = _canvas(size)
    pad = size * 0.08
    rect = QRectF(pad, pad, size - 2 * pad, size - 2 * pad)
    painter.setPen(Qt.NoPen)
    painter.setBrush(QColor("#132028"))
    painter.drawRoundedRect(rect, size * 0.18, size * 0.18)
    painter.setBrush(QColor("#3dbea5"))
    post_w = size * 0.12
    post_h = size * 0.38
    left = size * 0.28
    top = size * 0.34
    painter.drawRoundedRect(QRectF(left, top, post_w, post_h), 2, 2)
    painter.drawRoundedRect(QRectF(size - left - post_w, top, post_w, post_h), 2, 2)
    painter.drawRoundedRect(QRectF(left, top - size * 0.02, size - 2 * left, size * 0.12), 2, 2)
    painter.end()
    return pixmap


def app_icon() -> QIcon:
    icon = QIcon()
    for size in (16, 24, 32, 48, 64):
        icon.addPixmap(_app_pixmap(size))
    return icon


def _stroke_icon(size: int, color: str, draw) -> QIcon:
    pixmap, painter = _canvas(size)
    pen = QPen(QColor(color))
    pen.setWidthF(max(1.6, size / 11))
    pen.setCapStyle(Qt.RoundCap)
    pen.setJoinStyle(Qt.RoundJoin)
    painter.setPen(pen)
    painter.setBrush(Qt.NoBrush)
    draw(painter, size)
    painter.end()
    return QIcon(pixmap)


def nav_icon(kind: str, color: str = "#d5efe8") -> QIcon:
    """Draw a sidebar icon. Audit is a checklist, not a letter E."""
    size = 24

    def policy(painter: QPainter, side: int) -> None:
        body = QRectF(4, 3, side - 9, side - 6)
        painter.drawRoundedRect(body, 2, 2)
        painter.drawLine(QPointF(side - 9, 3), QPointF(side - 3, 9))
        painter.drawLine(QPointF(side - 9, 3), QPointF(side - 9, 9))
        painter.drawLine(QPointF(side - 9, 9), QPointF(side - 3, 9))
        painter.drawLine(QPointF(7, 11), QPointF(side - 10, 11))
        painter.drawLine(QPointF(7, 15), QPointF(side - 11, 15))

    def queue(painter: QPainter, side: int) -> None:
        painter.drawEllipse(QRectF(3, 3, side - 6, side - 6))
        painter.drawLine(QPointF(side / 2, 7), QPointF(side / 2, side / 2))
        painter.drawLine(QPointF(side / 2, side / 2), QPointF(side - 8, side / 2 + 1))

    def audit(painter: QPainter, side: int) -> None:
        box = side * 0.30
        gap = side * 0.18
        top = 3.0
        for index in range(2):
            y = top + index * (box + gap)
            painter.drawRoundedRect(QRectF(3, y, box, box), 1.5, 1.5)
            line_y = y + box / 2
            painter.drawLine(QPointF(3 + box + 3, line_y), QPointF(side - 3, line_y))
        check_y = top
        painter.drawLine(QPointF(4.2, check_y + box * 0.55), QPointF(3 + box * 0.42, check_y + box * 0.82))
        painter.drawLine(QPointF(3 + box * 0.42, check_y + box * 0.82), QPointF(3 + box * 0.95, check_y + box * 0.18))

    def settings(painter: QPainter, side: int) -> None:
        center = side / 2
        radius = side * 0.22
        painter.drawEllipse(QRectF(center - radius, center - radius, radius * 2, radius * 2))
        for angle in range(0, 360, 45):
            painter.save()
            painter.translate(center, center)
            painter.rotate(angle)
            painter.drawLine(QPointF(radius + 1.5, 0), QPointF(side * 0.42, 0))
            painter.restore()

    drawers = {
        "policy": policy,
        "queue": queue,
        "audit": audit,
        "settings": settings,
    }
    return _stroke_icon(size, color, drawers.get(kind, policy))
