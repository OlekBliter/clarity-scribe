"""Спільна основа спливних карток у стилі shadcn Popover (календар дати, список Select).

    class MyPopup(Popover):
        def __init__(self, anchor):
            super().__init__(anchor, "MyCard")       # стиль картки: QFrame#MyCard у theme.qss
            QVBoxLayout(self.card).addWidget(...)
    MyPopup(field).popup()

Картка лежить на прозорому вікні з тінню й плавно проявляється (POPOVER_FADE_MS).
Відкривається під «якорем» (полем) по його лівому краю, а якщо внизу не вміщається —
над ним. Клік поза карткою закриває її; клік по самому якорю лише закриває, а не
відкриває знову. Esc — закрити. Після закриття вікно видаляється (сигнал dismissed).

Тут же — малювання шевронів/галочок пером кольору тексту (іконок-файлів у темі немає).
"""
from __future__ import annotations

from PySide6.QtCore import (
    QAbstractAnimation,
    QEasingCurve,
    QPoint,
    QPointF,
    QPropertyAnimation,
    Qt,
    Signal,
)
from PySide6.QtGui import QColor, QPainter, QPen
from PySide6.QtWidgets import QFrame, QGraphicsDropShadowEffect, QVBoxLayout, QWidget

from src.app.ui import metrics

_SHADOW_RGBA = (15, 23, 42, 46)
_MUTED_ALPHA = 140  # приглушені шеврони на полях, як opacity-50 у shadcn


def muted(color: QColor) -> QColor:
    result = QColor(color)
    result.setAlpha(_MUTED_ALPHA)
    return result


def icon_painter(widget: QWidget, color: QColor) -> QPainter:
    painter = QPainter(widget)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    painter.setPen(QPen(color, metrics.ICON_STROKE, Qt.PenStyle.SolidLine,
                        Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
    return painter


def draw_chevron(painter: QPainter, center: QPointF, direction: str,
                 size: float = metrics.CHEVRON_SIZE) -> None:
    """Шеврон як у lucide: direction = down | left | right; size — довга сторона."""
    half = size / 2
    quarter = size / 4
    x, y = center.x(), center.y()
    if direction == "down":
        tip, ends = QPointF(x, y + quarter), (QPointF(x - half, y - quarter), QPointF(x + half, y - quarter))
    elif direction == "left":
        tip, ends = QPointF(x - quarter, y), (QPointF(x + quarter, y - half), QPointF(x + quarter, y + half))
    else:
        tip, ends = QPointF(x + quarter, y), (QPointF(x - quarter, y - half), QPointF(x - quarter, y + half))
    for end in ends:
        painter.drawLine(end, tip)


def draw_check(painter: QPainter, center: QPointF, size: float) -> None:
    """Галочка з пропорціями lucide Check (ширина 16 : висота 11); size — ширина."""
    k = size / 16
    x, y = center.x(), center.y()
    corner = QPointF(x - 3 * k, y + 5.5 * k)
    painter.drawLine(QPointF(x - 8 * k, y + 0.5 * k), corner)
    painter.drawLine(corner, QPointF(x + 8 * k, y - 5.5 * k))


def fade_in(window: QWidget) -> None:
    """М'яка поява вікна замість різкого відкриття."""
    window.setWindowOpacity(0.0)
    animation = QPropertyAnimation(window, b"windowOpacity", window)
    animation.setDuration(metrics.POPOVER_FADE_MS)
    animation.setStartValue(0.0)
    animation.setEndValue(1.0)
    animation.setEasingCurve(QEasingCurve.Type.OutCubic)
    animation.start(QAbstractAnimation.DeletionPolicy.DeleteWhenStopped)


class Popover(QWidget):
    """Спливне вікно з карткою self.card. Створюється на кожне відкриття."""

    dismissed = Signal()

    def __init__(self, anchor: QWidget, card_name: str) -> None:
        super().__init__(anchor, Qt.WindowType.Popup | Qt.WindowType.FramelessWindowHint
                         | Qt.WindowType.NoDropShadowWindowHint)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self._anchor = anchor

        outer = QVBoxLayout(self)
        outer.setContentsMargins(*(metrics.POPOVER_SHADOW,) * 4)
        self.card = QFrame(self)
        self.card.setObjectName(card_name)
        shadow = QGraphicsDropShadowEffect(self.card)
        shadow.setBlurRadius(metrics.POPOVER_SHADOW_BLUR)
        shadow.setOffset(0, metrics.POPOVER_SHADOW_OFFSET)
        shadow.setColor(QColor(*_SHADOW_RGBA))
        self.card.setGraphicsEffect(shadow)
        outer.addWidget(self.card)

    def popup(self) -> None:
        """Показати під якорем (або над ним) з плавною появою."""
        self.resize(self.sizeHint())  # не adjustSize: той для вікон ставить мінімум ~200 px
        self.move(self._position())
        fade_in(self)
        self.show()
        self.setFocus()

    def _position(self) -> QPoint:
        anchor = self._anchor
        inset = metrics.POPOVER_SHADOW
        gap = metrics.POPOVER_GAP
        pos = anchor.mapToGlobal(QPoint(-inset, anchor.height() + gap - inset))
        screen = anchor.screen().availableGeometry()
        if pos.y() + self.height() > screen.bottom():
            pos.setY(anchor.mapToGlobal(QPoint(0, -gap)).y() - self.height() + inset)
        pos.setX(max(screen.left(), min(pos.x(), screen.right() - self.width() + 1)))
        pos.setY(max(screen.top(), pos.y()))
        return pos

    def keyPressEvent(self, event) -> None:  # noqa: N802 (Qt API)
        if event.key() == Qt.Key.Key_Escape:
            self.close()
        else:
            super().keyPressEvent(event)

    def mousePressEvent(self, event) -> None:  # noqa: N802 (Qt API)
        anchor = self._anchor
        if anchor.rect().contains(anchor.mapFromGlobal(event.globalPosition().toPoint())):
            # Клік по самому якорю лише закриває картку, а не відкриває її знову
            self.setAttribute(Qt.WidgetAttribute.WA_NoMouseReplay)
        if not self.card.geometry().contains(event.position().toPoint()):
            self.close()  # клік поза карткою, зокрема по прозорій зоні тіні
            return
        super().mousePressEvent(event)

    def hideEvent(self, event) -> None:  # noqa: N802 (Qt API)
        super().hideEvent(event)
        self.dismissed.emit()
