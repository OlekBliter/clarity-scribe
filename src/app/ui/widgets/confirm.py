"""The app's standard confirmation dialog (title, text, "Cancel" + action).

    if ask_confirm(self, "Видалити пацієнта", "Текст…", "Видалити"):          # destructive action
    if ask_confirm(self, "Затвердити", "Текст…", "Затвердити", destructive=False)

Frameless rounded window; Esc and "Cancel" close it, and "Cancel" is the default button.
Appearance is defined in theme.qss (QDialog#ConfirmDialog, QFrame#ConfirmCard).
"""
from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QPainter
from PySide6.QtWidgets import (
    QDialog,
    QFrame,
    QGraphicsDropShadowEffect,
    QHBoxLayout,
    QLabel,
    QStyle,
    QStyleOption,
    QVBoxLayout,
    QWidget,
)

from src.app.ui import metrics, strings
from src.app.ui.widgets.buttons import danger_button, primary_button, secondary_button

_SHADOW_RGBA = (15, 23, 42, 80)


class ConfirmDialog(QDialog):
    def __init__(self, parent: QWidget | None, title: str, text: str, confirm_text: str,
                 destructive: bool = True) -> None:
        super().__init__(parent)
        self.setObjectName("ConfirmDialog")
        self.setWindowFlags(Qt.WindowType.Dialog | Qt.WindowType.FramelessWindowHint)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setModal(True)

        outer = QVBoxLayout(self)
        outer.setContentsMargins(*(metrics.CONFIRM_SHADOW_BLUR,) * 4)
        card = QFrame()
        card.setObjectName("ConfirmCard")
        card.setFixedWidth(metrics.CONFIRM_DIALOG_WIDTH)
        shadow = QGraphicsDropShadowEffect(card)
        shadow.setBlurRadius(metrics.CONFIRM_SHADOW_BLUR)
        shadow.setOffset(0, metrics.CONFIRM_SHADOW_OFFSET)
        shadow.setColor(QColor(*_SHADOW_RGBA))
        card.setGraphicsEffect(shadow)
        outer.addWidget(card, alignment=Qt.AlignmentFlag.AlignCenter)
        col = QVBoxLayout(card)
        col.setContentsMargins(*(metrics.CARD_PADDING,) * 4)
        col.setSpacing(metrics.SPACING)

        heading = QLabel(title)
        heading.setObjectName("CardTitle")
        heading.setAlignment(Qt.AlignmentFlag.AlignCenter)
        heading.setWordWrap(True)
        body = QLabel(text)
        body.setWordWrap(True)
        col.addWidget(heading)
        col.addWidget(body)

        row = QHBoxLayout()
        row.setSpacing(metrics.SPACING)
        row.addStretch(1)
        cancel = secondary_button(strings.CANCEL)
        confirm = (danger_button if destructive else primary_button)(confirm_text)
        cancel.clicked.connect(self.reject)
        confirm.clicked.connect(self.accept)
        row.addWidget(cancel)
        row.addWidget(confirm)
        col.addLayout(row)

        cancel.setDefault(True)
        cancel.setFocus()

    def paintEvent(self, event) -> None:
        option = QStyleOption()
        option.initFrom(self)
        painter = QPainter(self)
        self.style().drawPrimitive(QStyle.PrimitiveElement.PE_Widget, option, painter, self)
        event.accept()

    def showEvent(self, event) -> None:
        host = self.parentWidget().window() if self.parentWidget() else None
        if host is not None:
            self.setGeometry(host.geometry())
        super().showEvent(event)


def ask_confirm(parent: QWidget | None, title: str, text: str, confirm_text: str,
                destructive: bool = True) -> bool:
    """Return True if the doctor confirmed."""
    return ConfirmDialog(parent, title, text, confirm_text, destructive).exec() == QDialog.DialogCode.Accepted


def confirm_destructive(parent: QWidget, title: str, text: str,
                        confirm_text: str = strings.ROW_MENU_DELETE) -> bool:
    return ask_confirm(parent, title, text, confirm_text, destructive=True)
