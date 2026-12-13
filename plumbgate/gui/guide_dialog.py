"""The ? guide: step-by-step tours of the main screens (content in plumbgate.guide)."""
from __future__ import annotations

from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import (
    QComboBox,
    QDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from plumbgate.guide import PAGES, TOURS


class GuideDialog(QDialog):
    """Non-modal: the window behind it switches pages and outlines the widget each step is about."""

    def __init__(self, window, tour: str = "policy") -> None:
        super().__init__(window)
        self.window_ = window
        self.setObjectName("guideDialog")
        self.setWindowTitle("PlumbGate guide")
        self.setModal(False)
        self.resize(480, 280)
        root = QVBoxLayout(self)
        root.setContentsMargins(20, 20, 20, 16)
        root.setSpacing(8)
        self.tour_combo = QComboBox()
        self.tour_combo.setObjectName("guideTour")
        for key, item in TOURS.items():
            self.tour_combo.addItem(f"{item.title}: {item.summary}", key)
        self.step_page = QLabel()
        self.step_page.setObjectName("guideStepPage")
        self.step_page.setProperty("role", "muted")
        self.step_title = QLabel()
        self.step_title.setObjectName("guideStepTitle")
        self.step_title.setProperty("role", "emptyTitle")
        self.step_title.setWordWrap(True)
        self.step_text = QLabel()
        self.step_text.setObjectName("guideStepText")
        self.step_text.setProperty("role", "cardBody")
        self.step_text.setAlignment(Qt.AlignTop | Qt.AlignLeft)
        self.step_text.setWordWrap(True)
        self.step_text.setTextInteractionFlags(Qt.TextSelectableByMouse)
        self.counter = QLabel()
        self.counter.setObjectName("guideCounter")
        self.counter.setProperty("role", "muted")
        self.btn_back = QPushButton("Back")
        self.btn_back.setObjectName("guideBack")
        self.btn_back.setProperty("variant", "ghost")
        self.btn_next = QPushButton("Next")
        self.btn_next.setObjectName("guideNext")
        self.btn_next.setProperty("variant", "primary")
        self.btn_next.setDefault(True)
        buttons = QHBoxLayout()
        buttons.addWidget(self.counter, 1)
        buttons.addWidget(self.btn_back)
        buttons.addWidget(self.btn_next)
        root.addWidget(self.tour_combo)
        root.addSpacing(8)
        root.addWidget(self.step_page)
        root.addWidget(self.step_title)
        root.addWidget(self.step_text, 1)
        root.addLayout(buttons)
        self.outline = QFrame(window)
        self.outline.setObjectName("guideOutline")
        self.outline.setAttribute(Qt.WA_TransparentForMouseEvents, True)
        # Drawn by the theme: QFrame#guideOutline, a 2px accent border.
        self.outline.hide()
        self.tour_combo.currentIndexChanged.connect(lambda _i: self.go(0))
        self.btn_back.clicked.connect(lambda: self.go(self.index - 1))
        self.btn_next.clicked.connect(self._next)
        self.index = 0
        self.tour_combo.setCurrentIndex(list(TOURS).index(tour))
        self.go(0)

    @property
    def tour(self):
        return TOURS[self.tour_combo.currentData()]

    def go(self, index: int) -> None:
        steps = self.tour.steps
        self.index = max(0, min(index, len(steps) - 1))
        step = steps[self.index]
        self.window_.show_page(step.page)
        self.step_page.setText(PAGES[step.page])
        self.step_title.setText(step.title)
        self.step_text.setText(step.text)
        self.counter.setText(f"Step {self.index + 1} of {len(steps)}")
        self.btn_back.setEnabled(self.index > 0)
        self.btn_next.setText("Done" if self.index == len(steps) - 1 else "Next")
        QTimer.singleShot(0, self._outline_target)  # after the page switch has laid out

    def target(self) -> QWidget | None:
        name = self.tour.steps[self.index].widget
        return self.window_.findChild(QWidget, name) if name else None

    def _outline_target(self) -> None:
        widget = self.target()
        if widget is None or not widget.isVisible():
            self.outline.hide()
            return
        top_left = widget.mapTo(self.window_, widget.rect().topLeft())
        self.outline.setGeometry(top_left.x() - 4, top_left.y() - 4, widget.width() + 8, widget.height() + 8)
        self.outline.raise_()
        self.outline.show()

    def _next(self) -> None:
        if self.index == len(self.tour.steps) - 1:
            self.close()
        else:
            self.go(self.index + 1)

    def closeEvent(self, event) -> None:
        self.outline.hide()
        super().closeEvent(event)
