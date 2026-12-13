"""Theme, reviewer, data directory, and about."""
from __future__ import annotations

import plumbgate
from PySide6.QtCore import Qt, qVersion
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from plumbgate.gui.context import GuiContext
from plumbgate.gui.widgets.banner import Banner

_THEMES = (("System", "system"), ("Dark", "dark"), ("Light", "light"))


class SettingsPage(QWidget):
    """Settings and About. Theme and reviewer are stored in settings.json."""

    def __init__(self, ctx: GuiContext, parent=None) -> None:
        super().__init__(parent)
        self.setObjectName("pageSettings")
        self.ctx = ctx
        self._build()
        self.refresh()

    def _build(self) -> None:
        root = QVBoxLayout(self)
        root.setContentsMargins(24, 20, 24, 16)
        root.setSpacing(8)
        title = QLabel("Settings")
        title.setObjectName("sectionTitle")
        title.setProperty("role", "pageTitle")
        root.addWidget(title)
        self.banner = Banner()
        root.addWidget(self.banner)

        form = QFormLayout()
        form.setSpacing(8)
        self.theme_combo = QComboBox()
        self.theme_combo.setObjectName("themeCombo")
        self.theme_combo.setToolTip("Saved in settings.json. System follows the OS, also when it switches.")
        self.theme_combo.setMaximumWidth(240)
        for label, value in _THEMES:
            self.theme_combo.addItem(label, value)
        self.reviewer = QLineEdit()
        self.reviewer.setObjectName("reviewerDefault")
        self.reviewer.setPlaceholderText("Name used by the approval queue")
        self.reviewer.setToolTip("Remembered reviewer name")
        self.data_dir = QLabel()
        self.data_dir.setObjectName("dataDirLabel")
        self.data_dir.setTextInteractionFlags(Qt.TextSelectableByMouse)
        self.data_dir.setWordWrap(True)
        self.sync_theme = QCheckBox("Follow PlumbCenter theme (~/.plumbnote/settings.json)")
        self.sync_theme.setObjectName("syncThemeCheck")
        self.sync_theme.setToolTip("When PlumbCenter changes its theme, PlumbGate follows. PlumbGate never writes to ~/.plumbnote.")
        form.addRow("Theme", self.theme_combo)
        form.addRow("", self.sync_theme)
        self.update_check = QCheckBox("Check GitHub for a newer release at start-up")
        self.update_check.setObjectName("updateCheck")
        self.update_check.setToolTip("One request to api.github.com/repos/plumbnote/plumbgate/releases/latest; "
                                     "nothing else is sent. PLUMBGATE_NO_UPDATE_CHECK=1 also turns it off.")
        form.addRow("Reviewer", self.reviewer)
        form.addRow("Updates", self.update_check)
        form.addRow("Data directory", self.data_dir)
        integrity = QHBoxLayout()
        self.audit_integrity = QLabel()
        self.audit_integrity.setObjectName("auditIntegrity")
        self.audit_integrity.setWordWrap(True)
        self.audit_integrity.setTextInteractionFlags(Qt.TextSelectableByMouse)
        self.btn_verify_audit = QPushButton("Verify")
        self.btn_verify_audit.setObjectName("verifyAuditBtn")
        self.btn_verify_audit.setToolTip("Re-check the audit log hash chain for edited, removed or reordered entries")
        integrity.addWidget(self.audit_integrity, 1)
        integrity.addWidget(self.btn_verify_audit)
        form.addRow("Audit log", integrity)
        root.addLayout(form)

        about_title = QLabel("About")
        about_title.setObjectName("sectionTitle")
        about_title.setProperty("role", "sectionTitle")
        root.addWidget(about_title)
        self.version = QLabel()
        self.version.setObjectName("versionLabel")
        root.addWidget(self.version)
        self.about = QLabel()
        self.about.setObjectName("aboutText")
        self.about.setWordWrap(True)
        self.about.setTextInteractionFlags(Qt.TextSelectableByMouse)
        root.addWidget(self.about)

        providers_header = QHBoxLayout()
        providers_title = QLabel("Providers (read-only · ~/.plumbnote/providers.json)")
        providers_title.setObjectName("muted")
        self.btn_refresh_providers = QPushButton("Refresh")
        self.btn_refresh_providers.setObjectName("refreshProvidersBtn")
        self.btn_refresh_providers.setToolTip(
            "Reload read-only provider metadata from ~/.plumbnote/providers.json (never reads secrets)"
        )
        providers_header.addWidget(providers_title)
        providers_header.addStretch(1)
        providers_header.addWidget(self.btn_refresh_providers)
        root.addLayout(providers_header)
        self.providers = QListWidget()
        self.providers.setObjectName("providersList")
        self.providers.setToolTip("Read-only names, types, models, and enabled status. Secrets are never read or displayed.")
        root.addWidget(self.providers, 1)

        self.theme_combo.currentIndexChanged.connect(self._on_theme)
        self.reviewer.editingFinished.connect(self._on_reviewer)
        self.reviewer.textChanged.connect(self._on_reviewer_text)
        self.btn_refresh_providers.clicked.connect(self.refresh_providers)
        self.btn_verify_audit.clicked.connect(self.verify_audit)
        self.sync_theme.toggled.connect(self.ctx.set_sync_plumbcenter_theme)
        self.update_check.toggled.connect(self.ctx.set_check_updates)
        self.ctx.providers_changed.connect(self.refresh_providers)
        self.ctx.theme_changed.connect(lambda _t: self._sync_theme_widgets())

    def refresh(self) -> None:
        if self.ctx.settings_warning:
            self.banner.show_warning(self.ctx.settings_warning)
        elif self.banner.property("level") == "warn":
            self.banner.clear_message()
        self._sync_theme_widgets()
        if self.reviewer.text() != self.ctx.reviewer():
            self.reviewer.blockSignals(True)
            self.reviewer.setText(self.ctx.reviewer())
            self.reviewer.blockSignals(False)
        self.data_dir.setText(str(self.ctx.data_dir))
        self.version.setText(f"PlumbGate {plumbgate.__version__}  ·  Qt {qVersion()}")
        self.about.setText(
            "PlumbGate is a native desktop gate for agent tool calls. "
            "Policies default to deny. The approval queue and the audit log stay in the "
            "data directory on this machine. Provider metadata is read from "
            "~/.plumbnote/providers.json for display only — secrets are never read, "
            "stored, or shown. Plumbnote. MIT license."
        )
        self.refresh_providers()
        self.verify_audit()

    def verify_audit(self) -> None:
        """Show whether the audit log's hash chain is intact."""
        result = self.ctx.make_audit().verify(allow_legacy=True)
        if result.ok and result.legacy:
            self.audit_integrity.setText(
                f"PARTLY UNVERIFIED: {result.legacy} entries at the start have no hash (written before 1.2, "
                f"or inserted). The {result.chained} chained entries after them are intact."
            )
        elif result.ok:
            self.audit_integrity.setText(f"Hash chain intact: {result.chained} entries verified.")
        else:
            more = f" (+{len(result.problems) - 1} more)" if len(result.problems) > 1 else ""
            self.audit_integrity.setText(f"INTEGRITY CHECK FAILED: {result.problems[0]}{more}")

    def _sync_theme_widgets(self) -> None:
        preference = self.ctx.theme_preference()
        index = next((i for i, (_label, value) in enumerate(_THEMES) if value == preference), 0)
        self.theme_combo.blockSignals(True)
        self.theme_combo.setCurrentIndex(index)
        self.theme_combo.blockSignals(False)
        self.sync_theme.blockSignals(True)
        self.sync_theme.setChecked(self.ctx.sync_plumbcenter_theme())
        self.sync_theme.blockSignals(False)
        from plumbgate.updater import disabled_by_env

        self.update_check.blockSignals(True)
        self.update_check.setChecked(self.ctx.check_updates())
        self.update_check.setEnabled(not disabled_by_env())
        self.update_check.blockSignals(False)

    def refresh_providers(self) -> None:
        """Reload read-only provider metadata without touching secrets or keyring."""
        self.providers.clear()
        lines = self.ctx.provider_lines()
        if not lines:
            self.providers.addItem("None configured")
        else:
            for line in lines:
                self.providers.addItem(line)

    def focus_search(self) -> None:
        self.reviewer.setFocus()
        self.reviewer.selectAll()

    def _on_theme(self) -> None:
        preference = self.theme_combo.currentData()
        if isinstance(preference, str):
            self.ctx.set_theme_preference(preference)

    def _on_reviewer(self) -> None:
        self.ctx.set_reviewer(self.reviewer.text())

    def _on_reviewer_text(self, text: str) -> None:
        self.ctx.set_reviewer(text)
