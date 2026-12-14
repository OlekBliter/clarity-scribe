"""Shared base for shadcn-style Popover cards (date calendar, Select list).

    class MyPopup(Popover):
        def __init__(self, anchor):
            super().__init__(anchor, "MyCard")       # Card style: QFrame#MyCard in theme.qss.
            QVBoxLayout(self.card).addWidget(...)
    MyPopup(field).popup()

The card sits in a transparent window with a shadow and fades in (POPOVER_FADE_MS).
It opens below the "anchor" (field), aligned to its left edge (or right edge with align_right), or above it if there is
not enough room below. Clicking outside the card closes it; clicking the anchor only
closes it rather than reopening it. Esc closes it. The window is deleted on close (dismissed signal).

This module also draws chevrons and checkmarks using the text color (the theme has no icon files).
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
_MUTED_ALPHA = 140  # Muted field chevrons, like opacity-50 in shadcn.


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
    """lucide-style chevron: direction = down | left | right; size is the longer side."""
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
    """Checkmark with lucide Check proportions (width 16 : height 11); size is the width."""
    k = size / 16
    x, y = center.x(), center.y()
    corner = QPointF(x - 3 * k, y + 5.5 * k)
    painter.drawLine(QPointF(x - 8 * k, y + 0.5 * k), corner)
    painter.drawLine(corner, QPointF(x + 8 * k, y - 5.5 * k))


def fade_in(window: QWidget) -> None:
    """Fade in the window instead of opening it abruptly."""
    window.setWindowOpacity(0.0)
    animation = QPropertyAnimation(window, b"windowOpacity", window)
    animation.setDuration(metrics.POPOVER_FADE_MS)
    animation.setStartValue(0.0)
    animation.setEndValue(1.0)
    animation.setEasingCurve(QEasingCurve.Type.OutCubic)
    animation.start(QAbstractAnimation.DeletionPolicy.DeleteWhenStopped)


class Popover(QWidget):
    """Popover window containing self.card. Created each time it opens."""

    dismissed = Signal()

    def __init__(self, anchor: QWidget, card_name: str, *, align_right: bool = False) -> None:
        super().__init__(anchor, Qt.WindowType.Popup | Qt.WindowType.FramelessWindowHint
                         | Qt.WindowType.NoDropShadowWindowHint)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self._anchor = anchor
        self._align_right = align_right  # Align the card's right edge with the anchor's right edge.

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
        """Show below (or above) the anchor with a fade-in."""
        self.resize(self.sizeHint())  # Not adjustSize: that sets a ~200 px minimum for windows.
        self.move(self._position())
        fade_in(self)
        self.show()
        self.setFocus()

    def _position(self) -> QPoint:
        anchor = self._anchor
        inset = metrics.POPOVER_SHADOW
        gap = metrics.POPOVER_GAP
        x = anchor.width() - self.width() + inset if self._align_right else -inset
        pos = anchor.mapToGlobal(QPoint(x, anchor.height() + gap - inset))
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
            # Clicking the anchor only closes the card; it does not reopen it.
            self.setAttribute(Qt.WidgetAttribute.WA_NoMouseReplay)
        if not self.card.geometry().contains(event.position().toPoint()):
            self.close()  # Click outside the card, including the transparent shadow area.
            return
        super().mousePressEvent(event)

    def hideEvent(self, event) -> None:  # noqa: N802 (Qt API)
        super().hideEvent(event)
        self.dismissed.emit()
