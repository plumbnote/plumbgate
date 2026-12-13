"""The app icon (drawn at runtime) and the sidebar icons (Lucide, from plumbnote-common). No network assets."""
from __future__ import annotations

from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QColor, QIcon, QPainter, QPixmap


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


_NAV_ICONS = {"policy": "scroll-text", "queue": "inbox", "audit": "list-checks", "settings": "settings"}


def nav_icon(kind: str, color: str) -> QIcon:
    """A sidebar icon: Lucide (ISC), bundled with plumbnote-common, 16 px with a 1.75 stroke."""
    from plumbnote_common import qt as pn

    return pn.icon(_NAV_ICONS.get(kind, "scroll-text"), color, size=18)
