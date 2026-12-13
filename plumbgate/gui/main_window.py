"""Main window: sidebar, stacked pages, theme, and pending badge."""
from __future__ import annotations

import plumbgate
import threading

from PySide6.QtCore import QByteArray, Qt, QTimer, Signal
from PySide6.QtGui import QKeySequence, QShortcut
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QPushButton,
    QStackedWidget,
    QStatusBar,
    QVBoxLayout,
    QWidget,
)

from plumbgate.gui.context import GuiContext
from plumbgate.gui.icons import app_icon, nav_icon
from plumbgate.gui.palette import Command, CommandPalette
from plumbgate.gui.pages.approval_queue import ApprovalQueuePage
from plumbgate.gui.pages.audit_trail import AuditTrailPage
from plumbgate.gui.pages.policy_studio import PolicyStudioPage
from plumbgate.gui.pages.settings_page import SettingsPage
from plumbgate.gui.theme import apply_theme, current_tokens
from plumbgate.gui.widgets.empty_state import EmptyState


class NavButton(QPushButton):
    """Sidebar row: drawn icon, label, then an optional badge on the right."""

    def __init__(self, text: str, kind: str, object_name: str, *, badge: bool = False, parent=None) -> None:
        super().__init__(parent)
        self.kind = kind
        self.setAccessibleName(text)  # the button itself has no text; the label child carries it
        self.setObjectName(object_name)
        self.setProperty("navItem", True)
        self.setProperty("active", False)
        self.setCheckable(True)
        self.toggled.connect(self._mark_active)
        self.setCursor(Qt.PointingHandCursor)
        self.setMinimumHeight(32)
        row = QHBoxLayout(self)
        row.setContentsMargins(10, 4, 8, 4)
        row.setSpacing(8)
        self.icon_label = QLabel()
        self.icon_label.setObjectName("navIcon")
        self.icon_label.setFixedSize(16, 16)
        self.icon_label.setAttribute(Qt.WA_TransparentForMouseEvents, True)
        self.text_label = QLabel(text)
        self.text_label.setObjectName("navLabel")
        self.text_label.setAttribute(Qt.WA_TransparentForMouseEvents, True)
        row.addWidget(self.icon_label)
        row.addWidget(self.text_label)
        row.addStretch(1)
        self.badge: QLabel | None = None
        if badge:
            self.badge = QLabel()
            self.badge.setObjectName("pendingBadge")
            self.badge.setAttribute(Qt.WA_TransparentForMouseEvents, True)
            self.badge.hide()
            row.addWidget(self.badge)
        self.set_icon_color(current_tokens().text_muted)

    def _mark_active(self, checked: bool) -> None:
        self.setProperty("active", checked)
        self.style().unpolish(self)
        self.style().polish(self)

    def set_icon_color(self, color: str) -> None:
        pixmap = nav_icon(self.kind, color).pixmap(16, 16)
        self.icon_label.setPixmap(pixmap)

    def set_badge(self, count: int) -> None:
        if self.badge is None:
            return
        if count > 0:
            self.badge.setText(str(count))
            self.badge.setVisible(True)
        else:
            self.badge.hide()


class MainWindow(QMainWindow):
    """Native shell for the four PlumbGate pages."""

    update_checked = Signal(object)  # updater.UpdateResult, emitted from the check thread

    def __init__(self, ctx: GuiContext) -> None:
        super().__init__()
        self.ctx = ctx
        self.setObjectName("mainWindow")
        self.setWindowTitle(f"PlumbGate {plumbgate.__version__}")
        self.setWindowIcon(app_icon())
        self.setMinimumSize(1000, 640)
        self.resize(1200, 760)
        apply_theme(self._app(), ctx.resolved_theme())  # before the widgets exist: each is polished once
        self._build()
        self._sync_nav_icons(ctx.resolved_theme())
        self.ctx.theme_changed.connect(self._sync_nav_icons)
        self._restore_geometry()
        self._install_shortcuts()
        self.ctx.start_watching()
        self._timer = QTimer(self)
        self._timer.setInterval(1500)
        self._timer.timeout.connect(self._poll)
        self._timer.start()
        self.show_page(0)
        self._poll()
        self.guide = None
        self.update_checked.connect(self._show_update)
        self.update_thread: threading.Thread | None = None  # app.main starts it after show()

    def _sync_nav_icons(self, mode: str) -> None:
        t = current_tokens()
        for button in self._nav_buttons:
            button.set_icon_color(t.accent if button.isChecked() else t.text_muted)
        for empty in self.findChildren(EmptyState):
            empty.set_icon_color(t.text_muted)

    def _app(self):
        from PySide6.QtWidgets import QApplication

        return QApplication.instance()

    def _build(self) -> None:
        central = QWidget()
        central.setObjectName("appRoot")
        self.setCentralWidget(central)
        root = QHBoxLayout(central)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        sidebar = QFrame()
        sidebar.setObjectName("sidebar")
        sidebar.setFixedWidth(208)
        side = QVBoxLayout(sidebar)
        side.setContentsMargins(12, 16, 12, 12)
        side.setSpacing(2)
        brand = QLabel("PlumbGate")
        brand.setObjectName("brandTitle")
        tag = QLabel("Tool-call gate")
        tag.setObjectName("brandSubtitle")
        side.addWidget(brand)
        side.addWidget(tag)
        side.addSpacing(16)

        self.nav_policy = NavButton("Policy Studio", "policy", "navPolicyStudio")
        self.nav_queue = NavButton("Approval Queue", "queue", "navApprovalQueue", badge=True)
        self.nav_audit = NavButton("Audit Trail", "audit", "navAuditTrail")
        self.nav_settings = NavButton("Settings", "settings", "navSettings")
        self.nav_policy.setToolTip("Edit policies, simulate calls, run cases")
        self.nav_queue.setToolTip("Review pending tool calls")
        self.nav_audit.setToolTip("Search and export the audit log")
        self.nav_settings.setToolTip("Theme, reviewer, and about")
        self._nav_buttons = [self.nav_policy, self.nav_queue, self.nav_audit, self.nav_settings]
        for button in self._nav_buttons:
            side.addWidget(button)
        side.addStretch(1)
        root.addWidget(sidebar)

        self.stack = QStackedWidget()
        self.stack.setObjectName("pageStack")
        self.page_policy = PolicyStudioPage(self.ctx, self.stack)
        self.page_queue = ApprovalQueuePage(self.ctx, self.stack)
        self.page_audit = AuditTrailPage(self.ctx, self.stack)
        self.page_settings = SettingsPage(self.ctx, self.stack)
        self._pages = [self.page_policy, self.page_queue, self.page_audit, self.page_settings]
        for page in self._pages:
            self.stack.addWidget(page)
        root.addWidget(self.stack, 1)

        for index, button in enumerate(self._nav_buttons):
            button.clicked.connect(lambda _checked=False, i=index: self.show_page(i))

        status = QStatusBar()
        status.setObjectName("statusBar")
        self.setStatusBar(status)
        self.status_dir = QLabel(str(self.ctx.data_dir))
        self.status_dir.setObjectName("statusDataDir")
        self.status_dir.setTextInteractionFlags(Qt.TextSelectableByMouse)
        self.status_version = QLabel(f"v{plumbgate.__version__}")
        self.status_version.setObjectName("statusVersion")
        self.status_update = QLabel()
        self.status_update.setObjectName("statusUpdate")
        self.status_update.setOpenExternalLinks(True)
        self.status_update.hide()
        self.btn_guide = QPushButton("?  Guided tour")
        self.btn_guide.setObjectName("statusGuideBtn")
        self.btn_guide.setProperty("variant", "link")
        self.btn_guide.setToolTip("Open the guided tour of this screen (F1 or ?)")
        self.btn_guide.clicked.connect(lambda: self.open_guide())
        self.btn_commands = QPushButton("Ctrl+K  Commands")
        self.btn_commands.setObjectName("statusCommandsBtn")
        self.btn_commands.setProperty("variant", "link")
        self.btn_commands.setToolTip("Open the command palette (Ctrl+K)")
        self.btn_commands.clicked.connect(lambda: self.open_palette())
        status.addWidget(self.status_dir, 1)
        status.addPermanentWidget(self.status_update)
        status.addPermanentWidget(self.btn_guide)
        status.addPermanentWidget(self.btn_commands)
        status.addPermanentWidget(self.status_version)

    def show_page(self, index: int) -> None:
        if not 0 <= index < len(self._pages):
            return
        self.stack.setCurrentIndex(index)
        for button_index, button in enumerate(self._nav_buttons):
            button.setChecked(button_index == index)
        self._sync_nav_icons("")
        page = self._pages[index]
        refresh = getattr(page, "refresh", None)
        if callable(refresh):
            refresh()

    def current_page(self) -> QWidget:
        return self.stack.currentWidget()

    def _install_shortcuts(self) -> None:
        self.shortcut_save = QShortcut(QKeySequence("Ctrl+S"), self)
        self.shortcut_save.setObjectName("shortcutSave")
        self.shortcut_save.setContext(Qt.WindowShortcut)
        self.shortcut_save.activated.connect(lambda: self._call("save"))

        self.shortcut_open = QShortcut(QKeySequence("Ctrl+O"), self)
        self.shortcut_open.setObjectName("shortcutOpen")
        self.shortcut_open.setContext(Qt.WindowShortcut)
        self.shortcut_open.activated.connect(lambda: self._call("open_file"))

        self.shortcut_refresh = QShortcut(QKeySequence("F5"), self)
        self.shortcut_refresh.setObjectName("shortcutRefresh")
        self.shortcut_refresh.setContext(Qt.WindowShortcut)
        self.shortcut_refresh.activated.connect(lambda: self._call("refresh"))

        self.shortcut_find = QShortcut(QKeySequence("Ctrl+F"), self)
        self.shortcut_find.setObjectName("shortcutFind")
        self.shortcut_find.setContext(Qt.WindowShortcut)
        self.shortcut_find.activated.connect(lambda: self._call("focus_search"))

        self.shortcut_palette = QShortcut(QKeySequence("Ctrl+K"), self)
        self.shortcut_palette.setObjectName("shortcutPalette")
        self.shortcut_palette.setContext(Qt.WindowShortcut)
        self.shortcut_palette.activated.connect(self.open_palette)

        # ? opens the guide; a text field still receives a typed "?" (Qt gives it the key first).
        self.shortcut_guide = QShortcut(QKeySequence("?"), self)
        self.shortcut_guide.setObjectName("shortcutGuide")
        self.shortcut_guide.setContext(Qt.WindowShortcut)
        self.shortcut_guide.activated.connect(self.open_guide)
        self.shortcut_help = QShortcut(QKeySequence("F1"), self)
        self.shortcut_help.setObjectName("shortcutHelp")
        self.shortcut_help.setContext(Qt.WindowShortcut)
        self.shortcut_help.activated.connect(self.open_guide)

    def open_guide_on_first_run(self):
        """Open the guided tour once, the first time the app starts with this data directory."""
        if self.ctx.guide_shown():
            return None
        self.ctx.set_guide_shown()
        return self.open_guide()

    def open_guide(self, tour: str | None = None):
        """Show the guided tour for the current screen (or `tour`)."""
        from plumbgate.gui.guide_dialog import GuideDialog

        if tour is None:
            tour = ("policy", "queue", "audit", "settings")[self.stack.currentIndex()]
        if self.guide is not None:
            self.guide.close()
            self.guide.outline.deleteLater()
            self.guide.deleteLater()
        self.guide = GuideDialog(self, tour)
        self.guide.show()
        return self.guide

    def start_update_check(self) -> threading.Thread | None:
        """Ask GitHub for the latest release on a daemon thread: start-up never waits for the network."""
        if not self.ctx.check_updates():
            return None
        from plumbgate import updater

        def work() -> None:
            try:
                self.update_checked.emit(updater.check())
            except Exception:  # offline, rate-limited, window gone: say nothing
                pass

        thread = threading.Thread(target=work, name="plumbgate-update-check", daemon=True)
        thread.start()
        self.update_thread = thread
        return thread

    def _show_update(self, result) -> None:
        if not result.update_available:
            return
        self.status_update.setText(f'<a href="{result.url}">PlumbGate {result.latest} is available</a>')
        self.status_update.setToolTip(result.message)
        self.status_update.show()

    def commands(self) -> list[Command]:
        """Everything the command palette can run."""
        cmds = [
            Command("go.policy", "Go to Policy Studio", lambda: self.show_page(0)),
            Command("go.queue", "Go to Approval Queue", lambda: self.show_page(1)),
            Command("go.audit", "Go to Audit Trail", lambda: self.show_page(2)),
            Command("go.settings", "Go to Settings", lambda: self.show_page(3)),
            Command("templates", "Browse policy templates…", lambda: (self.show_page(0), self.page_policy.browse_templates())),
            Command("undo", "Undo rule edit", lambda: (self.show_page(0), self.page_policy.undo()), "Ctrl+Z"),
            Command("redo", "Redo rule edit", lambda: (self.show_page(0), self.page_policy.redo()), "Ctrl+Y"),
            Command("batch", "Batch simulate a tool-call log…", self._open_batch),
            Command("guide", "Guided tour of this screen", self.open_guide, "?"),
            Command("refresh", "Refresh current page", lambda: self._call("refresh"), "F5"),
            Command("save", "Save policy", lambda: (self.show_page(0), self._call("save")), "Ctrl+S"),
            Command("open", "Open policy file…", lambda: (self.show_page(0), self._call("open_file")), "Ctrl+O"),
            Command("search", "Focus search", lambda: self._call("focus_search"), "Ctrl+F"),
            Command("audit.export", "Export audit view…", lambda: (self.show_page(2), self.page_audit.export_view())),
            Command("providers.refresh", "Reload providers from PlumbCenter", self._reload_providers),
        ]
        for label, value in (("system", "system"), ("dark", "dark"), ("light", "light")):
            cmds.append(Command(f"theme.{value}", f"Theme: {label.capitalize()}",
                                lambda v=value: self.ctx.set_theme_preference(v)))
        return cmds

    def _open_batch(self) -> None:
        self.show_page(0)
        studio = self.page_policy
        studio.tabs.setCurrentWidget(studio.batch_tab)
        studio.batch_tab.import_log()

    def open_palette(self) -> None:
        palette = CommandPalette(self.commands(), self)
        palette.exec()

    def _reload_providers(self) -> None:
        self.ctx.check_external()
        self.page_settings.refresh_providers()

    def _call(self, name: str) -> None:
        page = self.current_page()
        method = getattr(page, name, None)
        if callable(method):
            method()

    def _poll(self) -> None:
        try:
            count = self.ctx.make_queue().pending_count()
        except Exception:
            count = 0
        self.nav_queue.set_badge(count)
        # Fallback for filesystems where QFileSystemWatcher misses events.
        self.ctx.check_external()

    def _restore_geometry(self) -> None:
        hex_value = self.ctx.geometry_hex()
        if not hex_value:
            return
        try:
            self.restoreGeometry(QByteArray.fromHex(hex_value.encode("ascii")))
        except Exception:
            return

    def stop_timers(self) -> None:
        """Stop all polling timers owned by the window and its pages."""
        self.ctx.stop_watching()
        for obj in (self, self.page_queue, self.page_audit):
            timer = getattr(obj, "_timer", None)
            if timer is not None and timer.isActive():
                timer.stop()

    def closeEvent(self, event) -> None:
        self.stop_timers()
        try:
            hex_value = bytes(self.saveGeometry().toHex()).decode("ascii")
            self.ctx.set_geometry_hex(hex_value)
            self.ctx.flush()
        except Exception:
            pass
        super().closeEvent(event)
