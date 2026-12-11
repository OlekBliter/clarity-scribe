"""Qt-віджет поля гри: малює мапу, клітинки й кота, повідомляє про події сигналами.

Віджет нічого не знає про екран, обробку запису й фасад.
API (узгоджено з Розробником 2):
    HexGameWidget(parent=None)
    new_game() -> None
    moves_changed(int)
    finished(bool won, int moves)
"""
from __future__ import annotations

from PySide6.QtCore import QPointF, QRectF, QSize, Signal
from PySide6.QtGui import QMouseEvent, QPainter, QPaintEvent, QPixmap, QResizeEvent
from PySide6.QtWidgets import QWidget

from src.app.ui.widgets.hex_game.board import Board, Key

FIELD_WIDTH = 720
FIELD_HEIGHT = 520
HEX_STEP = 13.0  # крок сітки
HEX_RADIUS = 11.85  # радіус малювання: однаковий зазор між клітинками
CAT_MOVE_MS = 300


class HexGameWidget(QWidget):
    """Поле 720:520, вписане в будь-який розмір, який дав батьківський layout."""

    moves_changed = Signal(int)
    finished = Signal(bool, int)  # won, moves

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._board: Board | None = None
        self._background: QPixmap | None = None  # кеш фону, скидається при зміні розміру
        self._hover: Key | None = None
        self._cat_pos: QPointF | None = None  # позиція кота під час анімації, у координатах поля
        self.setMouseTracking(True)

    # --- Публічне API -------------------------------------------------------

    def new_game(self) -> None:
        """Почати нову партію й перемалювати поле."""

    # --- Розміри ------------------------------------------------------------

    def sizeHint(self) -> QSize:
        return QSize(FIELD_WIDTH, FIELD_HEIGHT)

    def minimumSizeHint(self) -> QSize:
        return QSize(300, 217)

    # --- Qt-події -----------------------------------------------------------

    def paintEvent(self, event: QPaintEvent) -> None:
        """Фон з кешу, клітинки, пунктир шляху кота, кіт."""

    def resizeEvent(self, event: QResizeEvent) -> None:
        """Скинути кеш фону: його треба перемалювати під новий розмір."""
        super().resizeEvent(event)

    def mouseMoveEvent(self, event: QMouseEvent) -> None:
        """Оновити клітинку під курсором і форму курсора."""

    def mousePressEvent(self, event: QMouseEvent) -> None:
        """Хід гравця: board.play(), moves_changed і за потреби finished."""

    def leaveEvent(self, event) -> None:
        """Прибрати підсвітку наведення."""

    # --- Внутрішнє ----------------------------------------------------------

    def _field_rect(self) -> QRectF:
        """Прямокутник 720:520, вписаний у віджет по центру."""
        return QRectF()

    def _to_field(self, pos: QPointF) -> QPointF:
        """Перевести точку віджета в координати поля 720×520."""
        return QPointF()

    def _cell_at(self, pos: QPointF) -> Key | None:
        """Найближча клітинка в межах її радіуса, або None."""
        return None

    def _render_background(self) -> QPixmap:
        """Сітка, лінії районів, назви, аеропорт, масштаб «1 км», «© OpenStreetMap contributors»."""
        return QPixmap()

    def _paint_cells(self, painter: QPainter) -> None:
        """Вільні, наведена й закриті клітинки як QPolygonF."""

    def _paint_route(self, painter: QPainter) -> None:
        """Пунктир шляху кота з board.route()."""

    def _paint_cat(self, painter: QPainter) -> None:
        """Кіт з theme/images/cat_ragdoll.svg через QSvgRenderer."""

    def _animate_cat(self, start: QPointF, end: QPointF) -> None:
        """Перехід кота між клітинками (QVariantAnimation, CAT_MOVE_MS)."""
