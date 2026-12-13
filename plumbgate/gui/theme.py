"""PlumbGate's theme: the shared Plumbnote design system with PlumbGate's accent.

Tokens, the stylesheet, fonts and icons live in ``plumbnote_common`` so every Plumb app looks the
same. This module binds them to PlumbGate (app id, accent), adds rules for the few Qt widgets the
shared sheet leaves alone (tabs, group boxes, the date edit, QStatusBar), and keeps the names the
rest of the GUI already uses.
"""
from __future__ import annotations

from plumbnote_common import design
from plumbnote_common import qt as pn
from plumbnote_common.qt import _qpalette  # the shared QPalette for native dialogs and menus
from plumbnote_common.design import RADIUS, TYPE, Palette
from PySide6.QtWidgets import QApplication

APP_ID = "plumbgate"  # accent: amber, the colour of PlumbGate's tile in PlumbCenter
THEMES = ("system", "dark", "light")


def install_fonts(app: QApplication | None = None) -> tuple:
    """Register the bundled Inter and JetBrains Mono (SIL OFL). The stylesheet names only these."""
    return pn.load_fonts()


def system_is_dark() -> bool:
    return pn.resolve_theme("system") == "dark"


def resolve_theme(preference: str) -> str:
    """Map a stored preference (system|dark|light) to dark or light."""
    return pn.resolve_theme(preference)


def tokens(mode: str = "dark") -> Palette:
    """The palette for a theme preference ("system" follows the OS)."""
    return design.palette(resolve_theme(mode), APP_ID)


def current_tokens() -> Palette:
    """The palette the application is drawn with now (dark if no theme was applied yet)."""
    app = QApplication.instance()
    return tokens((app.property("plumbgateTheme") or "dark") if app is not None else "dark")


def build_stylesheet(mode: str = "dark") -> str:
    t = tokens(mode)
    return pn.build_stylesheet(t) + _app_rules(t)


def apply_theme(app: QApplication, mode: str) -> str:
    """Style the whole application; returns "dark" or "light". Cheapest before widgets exist."""
    install_fonts(app)
    t = tokens(mode)
    sheet = pn.build_stylesheet(t) + _app_rules(t)
    # State lives in Qt properties, so it survives a fresh PySide wrapper for the same QApplication.
    if app.property("plumbgateTheme") != t.name or app.styleSheet() != sheet:
        # One setStyleSheet: every later one repolishes the whole widget tree (~100 ms on a window).
        if not app.property("plumbgateFusion"):  # once: style().name() is "" under a stylesheet
            app.setStyle("Fusion")
            app.setProperty("plumbgateFusion", True)
        if app.styleSheet():
            # Swapping one stylesheet straight for another crashes Qt (access violation in the
            # repolish) once many widgets exist; clearing first costs one extra repolish per switch.
            app.setStyleSheet("")
        app.setPalette(_qpalette(t))
        app.setStyleSheet(sheet)
    app.setProperty("plumbgateTheme", t.name)
    return t.name


def _app_rules(t: Palette) -> str:
    r_sm, r_md, r_lg = RADIUS["sm"], RADIUS["md"], RADIUS["lg"]
    return f"""
/* ---- PlumbGate: widgets the shared sheet does not style ---- */
QWidget#appRoot, QStackedWidget#pageStack {{ background-color: {t.bg_window}; }}
QStatusBar#statusBar {{ background-color: {t.bg_sidebar}; border-top: 1px solid {t.border_subtle}; }}
QStatusBar#statusBar QLabel {{ font-size: {TYPE["caption"]}px; color: {t.text_muted}; padding: 0 6px; }}
QStatusBar::item {{ border: none; }}
QLabel#pendingBadge {{
    background-color: {t.accent}; color: {t.text_on_accent}; border-radius: {r_sm + 4}px;
    padding: 0 6px; font-size: {TYPE["caption"]}px; font-weight: 600; min-width: 8px;
}}
QLabel#muted {{ font-size: {TYPE["small"]}px; color: {t.text_muted}; }}
QTabWidget::pane {{ border: 1px solid {t.border_subtle}; border-radius: {r_lg}px; top: -1px; background-color: {t.bg_surface}; }}
QTabBar::tab {{
    background: transparent; color: {t.text_secondary}; border: none; border-bottom: 2px solid transparent;
    padding: 6px 12px; margin-right: 4px; font-weight: 500;
}}
QTabBar::tab:hover {{ color: {t.text_primary}; }}
QTabBar::tab:selected {{ color: {t.text_primary}; border-bottom-color: {t.accent}; }}
QGroupBox {{
    background-color: {t.bg_surface}; border: 1px solid {t.border_subtle}; border-radius: {r_lg}px;
    margin-top: 22px; padding: 12px; font-weight: 600;
}}
QGroupBox::title {{ subcontrol-origin: margin; left: 2px; padding: 0 2px; color: {t.text_primary}; }}
QDateEdit {{
    background-color: {t.bg_input}; color: {t.text_primary}; border: 1px solid {t.border_default};
    border-radius: {r_md}px; padding: 5px 9px; min-height: 18px;
}}
QDateEdit:focus {{ border-color: {t.accent}; }}
QDateEdit:disabled {{ background-color: {t.bg_surface_alt}; color: {t.text_muted}; border-color: {t.border_subtle}; }}
QCheckBox:disabled {{ color: {t.text_muted}; }}
QCheckBox::indicator:disabled {{ background-color: {t.bg_surface_alt}; border-color: {t.border_subtle}; }}
QPlainTextEdit, QTextEdit {{ font-family: "{design.FONT_MONO}"; font-size: {TYPE["small"]}px; }}
QLabel#defaultRow {{
    background-color: {t.neutral_soft}; color: {t.text_secondary}; border-radius: {r_md}px;
    padding: 7px 10px; font-weight: 500;
}}
QComboBox[decision="allow"] {{ background-color: {t.success_soft}; color: {t.success}; border-color: transparent; }}
QComboBox[decision="request_approval"] {{ background-color: {t.warning_soft}; color: {t.warning}; border-color: transparent; }}
QComboBox[decision="deny"] {{ background-color: {t.danger_soft}; color: {t.danger}; border-color: transparent; }}
QFrame#guideOutline {{ border: 2px solid {t.accent}; border-radius: {r_md}px; background: transparent; }}
QDialog#guideDialog {{ background-color: {t.bg_surface}; }}
"""
