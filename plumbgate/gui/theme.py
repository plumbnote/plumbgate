"""Dark and light stylesheets for the native PlumbGate window."""
from __future__ import annotations

import os

from PySide6.QtCore import Qt
from PySide6.QtGui import QFont, QFontDatabase
from PySide6.QtWidgets import QApplication

_FONTS_READY = False


def install_fonts(app: QApplication | None = None) -> None:
    """Register system fonts.

    The offscreen Qt platform does not ship a font directory, so text draws as
    empty boxes until a real font file is added to the application database.
    """
    global _FONTS_READY
    if app is None:
        app = QApplication.instance()
    if app is None or _FONTS_READY:
        return
    roots = [os.path.join(os.environ.get("WINDIR", r"C:\Windows"), "Fonts")]
    files = ("segoeui.ttf", "segoeuib.ttf", "consola.ttf", "arial.ttf")
    loaded = []
    for root in roots:
        for name in files:
            path = os.path.join(root, name)
            if not os.path.isfile(path):
                continue
            index = QFontDatabase.addApplicationFont(path)
            if index >= 0:
                loaded.extend(QFontDatabase.applicationFontFamilies(index))
    if loaded:
        app.setFont(QFont(loaded[0], 10))
        _FONTS_READY = True


def system_is_dark() -> bool:
    app = QApplication.instance()
    if app is None:
        return True
    try:
        return app.styleHints().colorScheme() == Qt.ColorScheme.Dark
    except Exception:
        return True


def resolve_theme(preference: str) -> str:
    """Map a stored preference (system|dark|light) to dark or light."""
    if preference == "light":
        return "light"
    if preference == "dark":
        return "dark"
    return "dark" if system_is_dark() else "light"


def apply_theme(app: QApplication, mode: str) -> None:
    install_fonts(app)
    app.setStyle("Fusion")
    app.setStyleSheet(DARK_QSS if mode != "light" else LIGHT_QSS)


_SHARED = """
* { font-family: "Segoe UI", "Helvetica Neue", sans-serif; font-size: 13px; }
QToolTip { padding: 4px 8px; border-radius: 4px; }
QGroupBox {
    font-weight: 600;
    margin-top: 14px;
    padding: 14px 10px 10px 10px;
    border-radius: 8px;
}
QGroupBox::title { subcontrol-origin: margin; left: 10px; padding: 0 4px; }
QLineEdit, QPlainTextEdit, QComboBox, QDateEdit, QSpinBox {
    border-radius: 6px;
    padding: 5px 8px;
    min-height: 18px;
}
QPushButton {
    border-radius: 6px;
    padding: 6px 12px;
    min-height: 18px;
}
QTableWidget { border-radius: 8px; gridline-color: transparent; }
QHeaderView::section {
    padding: 6px 8px;
    border: none;
    font-weight: 600;
}
QListWidget, QTreeWidget { border-radius: 8px; padding: 4px; }
QScrollBar:vertical { width: 10px; margin: 0; }
QScrollBar:horizontal { height: 10px; margin: 0; }
QScrollBar::handle { border-radius: 4px; min-height: 24px; }
QScrollBar::add-line, QScrollBar::sub-line { height: 0; width: 0; }
QStatusBar { padding: 2px 8px; }
QLabel#brand { font-size: 18px; font-weight: 700; }
QLabel#brandTag { font-size: 11px; }
QPushButton[nav="true"] {
    text-align: left;
    padding: 8px 12px;
    border: none;
    border-radius: 8px;
    background: transparent;
    font-size: 13px;
}
QLabel#pendingBadge {
    border-radius: 8px;
    padding: 1px 6px;
    font-size: 11px;
    font-weight: 700;
    background: #c4493a;
    color: white;
}
QPushButton[role="primary"] {
    background: #1f7a4d;
    color: #f4fff8;
    border: none;
    font-weight: 600;
    padding: 6px 16px;
}
QPushButton[role="primary"]:hover { background: #25925d; }
QPushButton[role="danger"] {
    background: #a33b32;
    color: #fff6f4;
    border: none;
    font-weight: 600;
    padding: 6px 16px;
}
QPushButton[role="danger"]:hover { background: #b6493f; }
QLabel[risk="low"] { background: #14362c; color: #8ee0c2; border-radius: 9px; padding: 2px 8px; }
QLabel[risk="medium"] { background: #3d3214; color: #f0d59a; border-radius: 9px; padding: 2px 8px; }
QLabel[risk="high"] { background: #3d1e1c; color: #f3b7b0; border-radius: 9px; padding: 2px 8px; }
QLabel#banner[level="warn"] { border-radius: 8px; padding: 8px 10px; }
QLabel#banner[level="info"] { border-radius: 8px; padding: 8px 10px; }
QLabel#defaultRow { padding: 8px 10px; border-radius: 6px; font-weight: 600; }
QPlainTextEdit { font-family: "Cascadia Mono", Consolas, monospace; font-size: 12px; }
"""

DARK_QSS = _SHARED + """
QMainWindow, QWidget#appRoot, QDialog { background: #12151c; color: #e7ecf3; }
QWidget#sidebar { background: #0e1219; }
QWidget#pageStack, QStackedWidget { background: #12151c; }
QLabel, QCheckBox, QRadioButton { color: #e7ecf3; }
QLabel#brandTag, QLabel#muted { color: #93a0b5; }
QLabel#sectionTitle { font-size: 15px; font-weight: 650; color: #f4f7fb; }
QPushButton[nav="true"] { color: #c5d0de; }
QPushButton[nav="true"]:hover { background: #1a2230; }
QPushButton[nav="true"]:checked {
    background: #17343a;
    color: #e9fffa;
    border-left: 3px solid #3dbea5;
}
QLineEdit, QPlainTextEdit, QComboBox, QDateEdit, QListWidget, QTableWidget {
    background: #171d29;
    color: #e7ecf3;
    border: 1px solid #2c3648;
    selection-background-color: #1f6f62;
    selection-color: #f4fffb;
}
QComboBox QAbstractItemView {
    background: #171d29;
    color: #e7ecf3;
    selection-background-color: #1f6f62;
}
QTableWidget { alternate-background-color: #1c2433; gridline-color: #2a3344; }
QHeaderView::section { background: #151b28; color: #b7c3d4; }
QGroupBox { border: 1px solid #2c3648; color: #e7ecf3; }
QPushButton { background: #243044; color: #e7ecf3; border: 1px solid #33415a; }
QPushButton:hover { background: #2d3c56; }
QPushButton#primary { background: #1f8f78; color: #f4fffb; border: none; }
QPushButton#primary:hover { background: #27a88c; }
QPushButton#danger { background: #8f3a34; color: #fff6f4; border: none; }
QPushButton#danger:hover { background: #a54840; }
QPushButton:disabled, QPushButton[role="primary"]:disabled, QPushButton[role="danger"]:disabled { background: #1a2130; color: #5d6a7e; border: 1px solid #263044; }
QStatusBar { background: #0e1219; color: #b7c3d4; }
QToolTip { background: #1b2433; color: #e7ecf3; border: 1px solid #33415a; }
QLabel#banner[level="warn"] { background: #3a3018; color: #f0d59a; border: 1px solid #6a5420; }
QLabel#banner[level="info"] { background: #1a2c3d; color: #c5ddf5; border: 1px solid #2c4a66; }
QLabel#defaultRow { background: #2a221c; color: #f0c7a2; }
QScrollBar::handle { background: #3a465c; }
QSplitter::handle { background: #1c2433; }
"""

LIGHT_QSS = _SHARED + """
QMainWindow, QWidget#appRoot, QDialog { background: #f3f5f8; color: #1c2430; }
QWidget#sidebar { background: #e6edf2; }
QWidget#pageStack, QStackedWidget { background: #f3f5f8; }
QLabel, QCheckBox, QRadioButton { color: #1c2430; }
QLabel#brandTag, QLabel#muted { color: #5c6b80; }
QLabel#sectionTitle { font-size: 15px; font-weight: 650; color: #14202c; }
QPushButton[nav="true"] { color: #243140; }
QPushButton[nav="true"]:hover { background: #d5e2ea; }
QPushButton[nav="true"]:checked {
    background: #d7f3ec;
    color: #0f3d36;
    border-left: 3px solid #0f766e;
}
QLineEdit, QPlainTextEdit, QComboBox, QDateEdit, QListWidget, QTableWidget {
    background: #ffffff;
    color: #1c2430;
    border: 1px solid #d0d7e2;
    selection-background-color: #cdeedf;
    selection-color: #12312c;
}
QComboBox QAbstractItemView {
    background: #ffffff;
    color: #1c2430;
    selection-background-color: #cdeedf;
}
QTableWidget { alternate-background-color: #f7f9fb; gridline-color: #e4e9f0; }
QHeaderView::section { background: #e8eef3; color: #3d4c5f; }
QGroupBox { border: 1px solid #d0d7e2; color: #1c2430; background: #ffffff; }
QPushButton { background: #ffffff; color: #1c2430; border: 1px solid #c9d2de; }
QPushButton:hover { background: #eef3f7; }
QPushButton#primary { background: #0f766e; color: #f4fffb; border: none; }
QPushButton#primary:hover { background: #149184; }
QPushButton#danger { background: #a33b32; color: #fff6f4; border: none; }
QPushButton#danger:hover { background: #b6493f; }
QPushButton:disabled, QPushButton[role="primary"]:disabled, QPushButton[role="danger"]:disabled { background: #eef1f5; color: #9aa5b3; border: 1px solid #d5dce5; }
QStatusBar { background: #e6edf2; color: #3d4c5f; }
QToolTip { background: #ffffff; color: #1c2430; border: 1px solid #c9d2de; }
QLabel#banner[level="warn"] { background: #fff4d8; color: #6a4b10; border: 1px solid #e3c27a; }
QLabel#banner[level="info"] { background: #e5f1fb; color: #1d3d5c; border: 1px solid #b7d2ea; }
QLabel#defaultRow { background: #fff1e4; color: #7a3e12; }
QLabel[risk="low"] { background: #d9f5ea; color: #0f5c48; }
QLabel[risk="medium"] { background: #fff1cc; color: #7a5a10; }
QLabel[risk="high"] { background: #fde2de; color: #8a2e28; }
QScrollBar::handle { background: #c3ced8; }
QSplitter::handle { background: #e1e7ee; }
"""
