from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import QApplication, QFrame, QHBoxLayout, QLabel, QPushButton


class WidgetHideNotice(QFrame):
    """Brief, non-modal undo notice on the primary screen."""

    def __init__(self, main_window, name, undo):
        super().__init__(
            main_window,
            Qt.WindowType.Tool | Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint,
        )
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        self.setFrameShape(QFrame.Shape.StyledPanel)
        translator = main_window.translator
        self.setWindowTitle(translator.translate("menu_widgets_undo_hide"))
        layout = QHBoxLayout(self)
        self.label = QLabel(translator.translate("widget_hidden_notice", name=name))
        self.label.setTextFormat(Qt.TextFormat.PlainText)
        self.label.setWordWrap(True)
        layout.addWidget(self.label, 1)
        self.undo_button = QPushButton(translator.translate("widget_hidden_undo"))
        self.undo_button.clicked.connect(undo)
        layout.addWidget(self.undo_button)
        dismiss = QPushButton(translator.translate("widget_hidden_dismiss"))
        dismiss.clicked.connect(self.close)
        layout.addWidget(dismiss)
        self.timer = QTimer(self)
        self.timer.setSingleShot(True)
        self.timer.timeout.connect(self.close)

    def show_on_primary(self):
        screen = QApplication.primaryScreen()
        if screen is not None:
            area = screen.availableGeometry()
            self.setFixedWidth(min(520, area.width()))
            self.adjustSize()
            self.move(
                area.left() + (area.width() - self.width()) // 2,
                max(area.top(), area.bottom() - self.height() - 16),
            )
        self.show()
        self.timer.start(8000)

    def closeEvent(self, event):
        self.timer.stop()
        super().closeEvent(event)
