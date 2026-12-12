"""Qt-віджет поля гри: малює мапу, клітинки й кота, повідомляє про події сигналами.

Віджет нічого не знає про екран, обробку запису й фасад.
API (узгоджено з Розробником 2):
    HexGameWidget(parent=None)  — одразу показує нову партію
    new_game() -> None          — почати партію заново
    moves_changed(int)          — після кожного ходу гравця і після new_game()
    finished(bool won, int moves)
        перемога — одразу після ходу; втеча — коли кіт добіг за межу поля
"""
from __future__ import annotations

import json
import math
from pathlib import Path

from PySide6.QtCore import QEasingCurve, QEvent, QPointF, QRectF, QSize, Qt, QVariantAnimation, Signal
from PySide6.QtGui import (
    QColor, QFont, QMouseEvent, QPainter, QPainterPath, QPaintEvent, QPen, QPixmap,
    QPolygonF, QResizeEvent,
)
from PySide6.QtSvg import QSvgRenderer
from PySide6.QtWidgets import QSizePolicy, QWidget

from src.app.ui import strings as S
from src.app.ui.widgets.hex_game.board import MAP_PATH, START, Board, Cell, Key, Outcome

FIELD_WIDTH = 720
FIELD_HEIGHT = 520
HEX_STEP = 13.0  # крок сітки: радіус шестикутника від центру до вершини
HEX_RADIUS = 11.85  # радіус малювання: однаковий зазор між клітинками
CAT_SIZE = 30.0  # висота кота в пікселях поля; ширина — за пропорціями SVG
CAT_FEET = 0.93  # частка висоти SVG, де тінь під лапами; вона стає трохи нижче центру клітинки
CAT_FEET_OFFSET = 3.0
CAT_MOVE_MS = 300
CAT_RUN_PX_PER_MS = 0.35  # швидкість втечі за межу поля
LABEL_PX = 10.0  # розмір підписів у пікселях поля

COLOR_FREE = QColor(46, 168, 104, round(0.32 * 255))
COLOR_HOVER = QColor(46, 168, 104, round(0.64 * 255))
COLOR_BLOCKED = QColor(214, 64, 54, round(0.72 * 255))

CAT_SVG = Path(__file__).resolve().parents[2] / "theme" / "images" / "cat_ragdoll.svg"


def _hex_polygon(center: QPointF, radius: float) -> QPolygonF:
    """Шестикутник гострим кутом угору (orientation: pointy у lviv_map.json)."""
    return QPolygonF([
        QPointF(center.x() + radius * math.cos(math.radians(60 * i - 30)),
                center.y() + radius * math.sin(math.radians(60 * i - 30)))
        for i in range(6)
    ])


class HexGameWidget(QWidget):
    """Поле 720:520, вписане в будь-який розмір, який дав батьківський layout."""

    moves_changed = Signal(int)
    finished = Signal(bool, int)  # won, moves

    def __init__(self, parent: QWidget | None = None, map_path: Path = MAP_PATH) -> None:
        super().__init__(parent)
        self._map = json.loads(Path(map_path).read_text("utf-8"))
        cells = [Cell(int(q), int(r), float(x), float(y)) for q, r, x, y in self._map["cells"]]
        self._board = Board(cells)
        self._centers: dict[Key, QPointF] = {c.key: QPointF(c.x, c.y) for c in cells}
        self._polygons: dict[Key, QPolygonF] = {
            key: _hex_polygon(center, HEX_RADIUS) for key, center in self._centers.items()
        }
        self._background: QPixmap | None = None  # кеш фону, скидається при зміні розміру
        self._hover: Key | None = None
        self._cat_pos = QPointF(self._centers[START])  # позиція кота, у координатах поля
        self._cat_facing = 1  # 1 — праворуч, -1 — ліворуч
        self._cat = QSvgRenderer(str(CAT_SVG), self)
        self._escape_pending = False  # finished(False, …) надсилається після анімації втечі

        self._animation = QVariantAnimation(self)
        self._animation.valueChanged.connect(self._on_cat_moved)
        self._animation.finished.connect(self._on_animation_finished)

        self.setMouseTracking(True)
        self.setAccessibleName(S.GAME_FIELD_A11Y)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        self._board.new_game()

    # --- Публічне API -------------------------------------------------------

    def new_game(self) -> None:
        """Почати нову партію й перемалювати поле."""
        self._animation.stop()
        self._escape_pending = False
        self._board.new_game()
        self._cat_pos = QPointF(self._centers[START])
        self._cat_facing = 1
        self._set_hover(None)
        self.update()
        self.moves_changed.emit(self._board.moves)

    # --- Розміри ------------------------------------------------------------

    def sizeHint(self) -> QSize:
        return QSize(FIELD_WIDTH, FIELD_HEIGHT)

    def minimumSizeHint(self) -> QSize:
        return QSize(300, 217)

    # --- Qt-події -----------------------------------------------------------

    def paintEvent(self, event: QPaintEvent) -> None:
        """Фон з кешу, клітинки, пунктир шляху кота, кіт."""
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        painter.drawPixmap(0, 0, self._background_pixmap())

        rect = self._field_rect()
        painter.translate(rect.topLeft())
        painter.scale(rect.width() / FIELD_WIDTH, rect.height() / FIELD_HEIGHT)
        painter.setClipRect(QRectF(0, 0, FIELD_WIDTH, FIELD_HEIGHT))
        self._paint_cells(painter)
        self._paint_route(painter)
        self._paint_cat(painter)

    def resizeEvent(self, event: QResizeEvent) -> None:
        """Скинути кеш фону: його треба перемалювати під новий розмір."""
        self._background = None
        super().resizeEvent(event)

    def changeEvent(self, event: QEvent) -> None:
        """Фон залежить від палітри й шрифту теми."""
        if event.type() in (QEvent.Type.PaletteChange, QEvent.Type.FontChange):
            self._background = None
            self.update()
        super().changeEvent(event)

    def mouseMoveEvent(self, event: QMouseEvent) -> None:
        """Оновити клітинку під курсором і форму курсора."""
        key = self._cell_at(event.position())
        self._set_hover(key if key is not None and self._playable(key) else None)

    def mousePressEvent(self, event: QMouseEvent) -> None:
        """Хід гравця: board.play(), moves_changed і за потреби finished."""
        if event.button() != Qt.MouseButton.LeftButton:
            return super().mousePressEvent(event)
        key = self._cell_at(event.position())
        if key is None or not self._playable(key):
            return
        previous = self._board.cat
        outcome = self._board.play(key)
        if outcome is Outcome.IGNORED:
            return
        self._set_hover(None)
        self.moves_changed.emit(self._board.moves)
        if outcome is Outcome.WON:
            self.update()
            self.finished.emit(True, self._board.moves)
        elif outcome is Outcome.ESCAPED:
            self._escape_pending = True
            self._animate_escape(self._centers[previous], self._centers[self._board.cat])
        else:
            self._animate_cat(self._cat_pos, self._centers[self._board.cat])

    def leaveEvent(self, event: QEvent) -> None:
        """Прибрати підсвітку наведення."""
        self._set_hover(None)
        super().leaveEvent(event)

    # --- Координати ---------------------------------------------------------

    def _field_rect(self) -> QRectF:
        """Прямокутник 720:520, вписаний у віджет по центру."""
        scale = min(self.width() / FIELD_WIDTH, self.height() / FIELD_HEIGHT)
        width, height = FIELD_WIDTH * scale, FIELD_HEIGHT * scale
        return QRectF((self.width() - width) / 2, (self.height() - height) / 2, width, height)

    def _to_field(self, pos: QPointF) -> QPointF:
        """Перевести точку віджета в координати поля 720×520."""
        rect = self._field_rect()
        if rect.isEmpty():
            return QPointF(-1, -1)
        return QPointF((pos.x() - rect.x()) * FIELD_WIDTH / rect.width(),
                       (pos.y() - rect.y()) * FIELD_HEIGHT / rect.height())

    def _cell_at(self, pos: QPointF) -> Key | None:
        """Найближча клітинка в межах її радіуса, або None."""
        point = self._to_field(pos)
        best, best_distance = None, HEX_STEP
        for key, center in self._centers.items():
            distance = math.hypot(point.x() - center.x(), point.y() - center.y())
            if distance <= best_distance:
                best, best_distance = key, distance
        return best

    def _playable(self, key: Key) -> bool:
        return not self._board.finished and self._board.is_free(key)

    def _set_hover(self, key: Key | None) -> None:
        if key == self._hover:
            return
        self._hover = key
        if key is None:
            self.unsetCursor()
        else:
            self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.update()

    # --- Малювання ----------------------------------------------------------

    def _background_pixmap(self) -> QPixmap:
        ratio = self.devicePixelRatioF()
        if self._background is None or self._background.devicePixelRatioF() != ratio:
            self._background = self._render_background(ratio)
        return self._background

    def _render_background(self, ratio: float = 1.0) -> QPixmap:
        """Сітка, лінії районів, назви, аеропорт, масштаб «1 км», «© OpenStreetMap contributors»."""
        pixmap = QPixmap(max(1, math.ceil(self.width() * ratio)), max(1, math.ceil(self.height() * ratio)))
        pixmap.setDevicePixelRatio(ratio)
        pixmap.fill(Qt.GlobalColor.transparent)

        painter = QPainter(pixmap)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setRenderHint(QPainter.RenderHint.TextAntialiasing)
        rect = self._field_rect()
        painter.translate(rect.topLeft())
        painter.scale(rect.width() / FIELD_WIDTH, rect.height() / FIELD_HEIGHT)
        ink = self.palette().windowText().color()

        # Сітка: контури шестикутників по всьому полю, клітинки міста ляжуть поверх.
        painter.setPen(QPen(self._tint(ink, 0.10), 0.6))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        origin = self._centers[START]
        row, col = HEX_STEP * 1.5, HEX_STEP * math.sqrt(3)
        for r in range(math.floor(-origin.y() / row) - 1, math.ceil((FIELD_HEIGHT - origin.y()) / row) + 2):
            for q in range(math.floor(-origin.x() / col - r / 2) - 1,
                           math.ceil((FIELD_WIDTH - origin.x()) / col - r / 2) + 2):
                if (q, r) not in self._centers:
                    center = QPointF(origin.x() + col * (q + r / 2), origin.y() + row * r)
                    painter.drawPolygon(_hex_polygon(center, HEX_RADIUS))

        # Лінії між районами.
        painter.setPen(QPen(self._tint(ink, 0.45), 1.0, Qt.PenStyle.DashLine))
        for line in self._map["district_lines"]:
            painter.drawPolyline(QPolygonF([QPointF(x, y) for x, y in line]))

        # Назви районів.
        font = QFont(self.font())
        font.setPixelSize(round(LABEL_PX))
        font.setWeight(QFont.Weight.DemiBold)
        painter.setFont(font)
        painter.setPen(self._tint(ink, 0.75))
        for district in self._map["districts"]:
            label = QRectF(district["x"] - 60, district["y"] - 8, 120, 16)
            painter.drawText(label, Qt.AlignmentFlag.AlignCenter, district["name"])

        self._paint_airport(painter, QPointF(*self._map["airport"]), ink)

        # Масштаб «1 км» і підпис OSM.
        font.setWeight(QFont.Weight.Normal)
        font.setPixelSize(round(LABEL_PX * 0.9))
        painter.setFont(font)
        km = self._map["px_per_km"]
        painter.setPen(QPen(self._tint(ink, 0.7), 1.4, Qt.PenStyle.SolidLine, Qt.PenCapStyle.FlatCap))
        painter.drawPolyline(QPolygonF([QPointF(14, 498), QPointF(14, 502), QPointF(14 + km, 502),
                                        QPointF(14 + km, 498)]))
        painter.drawText(QRectF(14, 482, km + 40, 14), Qt.AlignmentFlag.AlignLeft, S.GAME_SCALE_1KM)
        painter.setPen(self._tint(ink, 0.6))
        painter.drawText(QRectF(0, 0, FIELD_WIDTH - 10, FIELD_HEIGHT - 8),
                         Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignBottom, self._map["attribution"])
        painter.end()
        return pixmap

    def _paint_airport(self, painter: QPainter, at: QPointF, ink: QColor) -> None:
        """Значок літака в колі."""
        painter.save()
        painter.translate(at)
        painter.setPen(QPen(self._tint(ink, 0.55), 0.8))
        painter.setBrush(self.palette().window().color())
        painter.drawEllipse(QPointF(0, 0), 7, 7)
        plane = QPainterPath()
        plane.addRoundedRect(QRectF(-0.8, -5, 1.6, 10), 0.8, 0.8)  # фюзеляж
        plane.addPolygon(QPolygonF([QPointF(-5, 1), QPointF(0, -2), QPointF(5, 1), QPointF(0, 0)]))  # крила
        plane.addPolygon(QPolygonF([QPointF(-2.2, 5), QPointF(0, 3.4), QPointF(2.2, 5)]))  # хвіст
        painter.rotate(45)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(self._tint(ink, 0.7))
        painter.drawPath(plane)
        painter.restore()

    def _paint_cells(self, painter: QPainter) -> None:
        """Вільні, наведена й закриті клітинки як QPolygonF."""
        painter.setPen(Qt.PenStyle.NoPen)
        for key, polygon in self._polygons.items():
            if key in self._board.blocked:
                painter.setBrush(COLOR_BLOCKED)
            elif key == self._hover:
                painter.setBrush(COLOR_HOVER)
            else:
                painter.setBrush(COLOR_FREE)
            painter.drawPolygon(polygon)

    def _paint_route(self, painter: QPainter) -> None:
        """Пунктир шляху кота з board.route()."""
        route = self._board.route()
        if len(route) < 2:
            return
        points = [self._cat_pos] + [self._centers[key] for key in route[1:]]
        pen = QPen(self._tint(self.palette().windowText().color(), 0.55), 1.6, Qt.PenStyle.DashLine,
                   Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin)
        pen.setDashPattern([3, 3])
        painter.setPen(pen)
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawPolyline(QPolygonF(points))

    def _paint_cat(self, painter: QPainter) -> None:
        """Кіт з theme/images/cat_ragdoll.svg через QSvgRenderer."""
        if not self._cat.isValid():
            return
        painter.save()
        painter.translate(self._cat_pos)
        painter.scale(self._cat_facing, 1)
        box = self._cat.viewBoxF()
        width = CAT_SIZE * box.width() / box.height() if box.height() else CAT_SIZE
        top = CAT_FEET_OFFSET - CAT_SIZE * CAT_FEET
        self._cat.render(painter, QRectF(-width / 2, top, width, CAT_SIZE))
        painter.restore()

    # --- Анімація -----------------------------------------------------------

    def _animate_cat(self, start: QPointF, end: QPointF) -> None:
        """Перехід кота між клітинками (QVariantAnimation, CAT_MOVE_MS)."""
        self._animation.stop()
        self._face_towards(start, end)
        self._animation.setKeyValues([])
        self._animation.setStartValue(QPointF(start))
        self._animation.setEndValue(QPointF(end))
        self._animation.setDuration(CAT_MOVE_MS)
        self._animation.setEasingCurve(QEasingCurve.Type.InOutQuad)
        self._animation.start()

    def _animate_escape(self, previous: QPointF, edge: QPointF) -> None:
        """Крок на крайню клітинку, далі біг тим самим напрямком за межу поля."""
        self._animation.stop()
        dx, dy = edge.x() - previous.x(), edge.y() - previous.y()
        length = math.hypot(dx, dy) or 1.0
        dx, dy = dx / length, dy / length
        # Відстань від крайньої клітинки до точки, де кіт повністю зник за полем.
        margin = CAT_SIZE
        limits = []
        if dx:
            limits.append(((FIELD_WIDTH + margin if dx > 0 else -margin) - edge.x()) / dx)
        if dy:
            limits.append(((FIELD_HEIGHT + margin if dy > 0 else -margin) - edge.y()) / dy)
        run = min(t for t in limits if t > 0)
        exit_point = QPointF(edge.x() + dx * run, edge.y() + dy * run)

        step_ms = CAT_MOVE_MS
        run_ms = run / CAT_RUN_PX_PER_MS
        self._face_towards(previous, edge)
        self._animation.setDuration(round(step_ms + run_ms))
        self._animation.setEasingCurve(QEasingCurve.Type.Linear)
        self._animation.setKeyValues([(0.0, QPointF(self._cat_pos)),
                                      (step_ms / (step_ms + run_ms), QPointF(edge)),
                                      (1.0, exit_point)])
        self._animation.start()

    def _on_cat_moved(self, value: QPointF) -> None:
        self._cat_pos = QPointF(value)
        self.update()

    def _on_animation_finished(self) -> None:
        if self._escape_pending:
            self._escape_pending = False
            self.finished.emit(False, self._board.moves)

    def _face_towards(self, start: QPointF, end: QPointF) -> None:
        if abs(end.x() - start.x()) > 0.5:
            self._cat_facing = 1 if end.x() > start.x() else -1

    @staticmethod
    def _tint(color: QColor, alpha: float) -> QColor:
        tinted = QColor(color)
        tinted.setAlphaF(alpha)
        return tinted
