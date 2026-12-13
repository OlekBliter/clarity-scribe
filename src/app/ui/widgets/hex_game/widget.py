"""Qt game board widget: draws the map, cells, and cat, and emits signals for events.

The widget knows nothing about the screen, recording processing, or facade.
API (agreed with Developer 2):
    HexGameWidget(parent=None)  — immediately starts a new game
    new_game() -> None          — start a new game
    field_rect() -> QRectF      — location of the 720:520 board in the widget (for overlays)
    moves_changed(int)          — after each player move and after new_game()
    finished(bool won, int moves)
        win — immediately after the move; escape — once the cat runs beyond the city boundary
"""
from __future__ import annotations

import json
import math
import xml.etree.ElementTree as ET
from pathlib import Path

from PySide6.QtCore import (
    QByteArray, QEasingCurve, QElapsedTimer, QEvent, QPointF, QRectF, QSize, Qt, QTimer,
    QVariantAnimation, Signal,
)
from PySide6.QtGui import (
    QColor, QFont, QMouseEvent, QPainter, QPainterPath, QPaintEvent, QPen, QPixmap, QPolygonF,
    QResizeEvent, QShowEvent, QHideEvent,
)
from PySide6.QtSvg import QSvgRenderer
from PySide6.QtWidgets import QSizePolicy, QWidget

from src.app.ui import strings as S
from src.app.ui.widgets.hex_game.board import DIRECTIONS, MAP_PATH, START, Board, Cell, Key, Outcome

FIELD_WIDTH = 720
FIELD_HEIGHT = 520
HEX_STEP = 13.0  # Grid step: distance from a hexagon's center to a vertex.
HEX_RADIUS = 11.85  # Drawing radius: keeps the gap between cells consistent.
BOARD_RADIUS = 10.0  # Board corner radius, in widget pixels.

# Cat: 42×50 in board pixels; the cell center is 42 px from the top of the image.
CAT_WIDTH = 42.0
CAT_HEIGHT = 50.0
CAT_ANCHOR_X = 21.0
CAT_ANCHOR_Y = 42.0
CAT_MOVE_MS = 340
CAT_EXIT_STEPS = 1.7  # Number of grid steps the cat runs past the edge cell.
FRAME_MS = 33  # Frame interval for tail and eye animation.
TAIL_PERIOD_MS = 2600
TAIL_ANGLE = -9.0
TAIL_PIVOT = QPointF(32, 50)  # In the cat SVG's coordinate space (48×58).
BLINK_PERIOD_MS = 4500
EYES_PIVOT = QPointF(24, 19.6)

# Board palette (as in the CatLviv_demo prototype).
COLOR_DISTRICT = QColor("#cdd6c8")
COLOR_LABEL = QColor("#7f8b7d")
COLOR_FREE = QColor(46, 168, 104, round(0.32 * 255))
COLOR_HOVER = QColor(46, 168, 104, round(0.64 * 255))
COLOR_CAT_CELL = QColor(46, 168, 104, round(0.5 * 255))
COLOR_BLOCKED = QColor(214, 64, 54, round(0.72 * 255))
COLOR_ROUTE = QColor(18, 58, 45, round(0.65 * 255))
ROUTE_WIDTH = 2.2

CAT_SVG = Path(__file__).resolve().parents[2] / "assets" / "cat_ragdoll.svg"


def _hex_polygon(center: QPointF, radius: float) -> QPolygonF:
    """Hexagon with a vertex pointing up (orientation: pointy in lviv_map.json)."""
    return QPolygonF([
        QPointF(center.x() + radius * math.cos(math.radians(60 * i - 30)),
                center.y() + radius * math.sin(math.radians(60 * i - 30)))
        for i in range(6)
    ])


def _hex_offset(dq: int, dr: int) -> QPointF:
    """Pixel offset for (dq, dr) steps on the axial grid."""
    return QPointF(HEX_STEP * math.sqrt(3) * (dq + dr / 2), HEX_STEP * 1.5 * dr)


def _blink_scale(phase: float) -> float:
    """Vertical eye scale: open through 94% of the period, blink through 96%, reopen by 100%."""
    if phase < 0.94:
        return 1.0
    if phase < 0.96:
        return 1.0 - 0.9 * (phase - 0.94) / 0.02
    return 0.1 + 0.9 * (phase - 0.96) / 0.04


class _CatSprite:
    """Ragdoll cat from cat_ragdoll.svg, split into layers to move the tail and blink.

    The file is not modified: layers are assembled in memory from its elements. If the file
    structure differs from what is expected, the cat is drawn whole and without animation.
    """

    def __init__(self, path: Path) -> None:
        self.layers: list[tuple[str, QSvgRenderer]] = []
        self.whole = QSvgRenderer(str(path))
        try:
            self.layers = self._split(path.read_bytes())
        except (OSError, ET.ParseError, ValueError):
            self.layers = []

    @staticmethod
    def _split(data: bytes) -> list[tuple[str, QSvgRenderer]]:
        ns = "{http://www.w3.org/2000/svg}"
        ET.register_namespace("", ns[1:-1])
        root = ET.fromstring(data)
        defs = root.find(f"{ns}defs")
        parts = [child for child in root if child.tag not in (f"{ns}defs", f"{ns}title", f"{ns}metadata")]
        tail = next(i for i, el in enumerate(parts) if "rdTail" in el.get("stroke", ""))
        eyes = next(i for i, el in enumerate(parts)
                    if el.tag == f"{ns}g" and any(e.get("fill") == "#3f7fd6" for e in el))
        if not tail < eyes:
            raise ValueError("unexpected cat layout")
        groups = [("static", parts[:tail]), ("tail", [parts[tail]]), ("static", parts[tail + 1:eyes]),
                  ("eyes", [parts[eyes]]), ("static", parts[eyes + 1:])]
        layers = []
        for name, elements in groups:
            svg = ET.Element(f"{ns}svg", {"viewBox": root.get("viewBox", "0 0 48 58"),
                                          "width": root.get("width", "48"), "height": root.get("height", "58")})
            if defs is not None:
                svg.append(defs)
            svg.extend(elements)
            renderer = QSvgRenderer(QByteArray(ET.tostring(svg)))
            if not renderer.isValid():
                raise ValueError("cat layer is not valid SVG")
            layers.append((name, renderer))
        return layers

    @property
    def animated(self) -> bool:
        return bool(self.layers)

    def paint(self, painter: QPainter, target: QRectF, elapsed_ms: int) -> None:
        """Draw the cat in target (painter coordinates), at the animation phase elapsed_ms."""
        if not self.layers:
            if self.whole.isValid():
                self.whole.render(painter, target)
            return
        box = self.layers[0][1].viewBoxF()
        tail_phase = (elapsed_ms % TAIL_PERIOD_MS) / TAIL_PERIOD_MS
        tail_angle = TAIL_ANGLE * (1 - math.cos(2 * math.pi * tail_phase)) / 2
        eyes_scale = _blink_scale((elapsed_ms % BLINK_PERIOD_MS) / BLINK_PERIOD_MS)
        for name, renderer in self.layers:
            painter.save()
            painter.translate(target.topLeft())
            painter.scale(target.width() / box.width(), target.height() / box.height())
            if name == "tail":
                painter.translate(TAIL_PIVOT)
                painter.rotate(tail_angle)
                painter.translate(-TAIL_PIVOT)
            elif name == "eyes":
                painter.translate(EYES_PIVOT)
                painter.scale(1, eyes_scale)
                painter.translate(-EYES_PIVOT)
            renderer.render(painter, box)
            painter.restore()


class HexGameWidget(QWidget):
    """720:520 board, fitted to any size provided by the parent layout."""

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
        self._background: QPixmap | None = None  # Background cache, cleared when the size changes.
        self._hover: Key | None = None
        self._cat_pos = QPointF(self._centers[START])  # Cat position in board coordinates.
        self._cat = _CatSprite(CAT_SVG)
        self._escape_pending = False  # Emit finished(False, ...) after the escape animation.

        self._animation = QVariantAnimation(self)
        self._animation.setDuration(CAT_MOVE_MS)
        easing = QEasingCurve(QEasingCurve.Type.BezierSpline)  # cubic-bezier(.3, 1.4, .5, 1): slight bounce.
        easing.addCubicBezierSegment(QPointF(0.3, 1.4), QPointF(0.5, 1.0), QPointF(1.0, 1.0))
        self._animation.setEasingCurve(easing)
        self._animation.valueChanged.connect(self._on_cat_moved)
        self._animation.finished.connect(self._on_animation_finished)

        self._clock = QElapsedTimer()
        self._clock.start()
        self._frames = QTimer(self)
        self._frames.setInterval(FRAME_MS)
        self._frames.timeout.connect(self._update_cat)

        self.setMouseTracking(True)
        self.setAccessibleName(S.GAME_FIELD_A11Y)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        self._board.new_game()

    # --- Public API ---------------------------------------------------------

    def new_game(self) -> None:
        """Start a new game and redraw the board."""
        self._animation.stop()
        self._escape_pending = False
        self._board.new_game()
        self._cat_pos = QPointF(self._centers[START])
        self._set_hover(None)
        self.update()
        self.moves_changed.emit(self._board.moves)

    def field_rect(self) -> QRectF:
        """720:520 rectangle fitted to the center of the widget."""
        scale = min(self.width() / FIELD_WIDTH, self.height() / FIELD_HEIGHT)
        width, height = FIELD_WIDTH * scale, FIELD_HEIGHT * scale
        return QRectF((self.width() - width) / 2, (self.height() - height) / 2, width, height)

    # --- Sizing -------------------------------------------------------------

    def sizeHint(self) -> QSize:
        return QSize(FIELD_WIDTH, FIELD_HEIGHT)

    def minimumSizeHint(self) -> QSize:
        return QSize(300, 217)

    # --- Qt events ----------------------------------------------------------

    def paintEvent(self, event: QPaintEvent) -> None:
        """Draw the cached background, cells, dotted cat path, and cat."""
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        painter.drawPixmap(0, 0, self._background_pixmap())

        rect = self.field_rect()
        clip = QPainterPath()
        clip.addRoundedRect(rect, BOARD_RADIUS, BOARD_RADIUS)
        painter.setClipPath(clip)
        painter.translate(rect.topLeft())
        painter.scale(rect.width() / FIELD_WIDTH, rect.height() / FIELD_HEIGHT)
        self._paint_cells(painter)
        self._paint_route(painter)
        self._paint_cat(painter)

    def resizeEvent(self, event: QResizeEvent) -> None:
        """Clear the background cache so it can be redrawn at the new size."""
        self._background = None
        super().resizeEvent(event)

    def changeEvent(self, event: QEvent) -> None:
        """Background labels depend on the theme font."""
        if event.type() == QEvent.Type.FontChange:
            self._background = None
            self.update()
        super().changeEvent(event)

    def showEvent(self, event: QShowEvent) -> None:
        """Animate the tail and eyes only while the board is visible."""
        if self._cat.animated:
            self._frames.start()
        super().showEvent(event)

    def hideEvent(self, event: QHideEvent) -> None:
        self._frames.stop()
        super().hideEvent(event)

    def mouseMoveEvent(self, event: QMouseEvent) -> None:
        """Update the cell under the cursor and the cursor shape."""
        key = self._cell_at(event.position())
        self._set_hover(key if key is not None and self._playable(key) else None)

    def mousePressEvent(self, event: QMouseEvent) -> None:
        """Player's turn: board.play(), moves_changed, and finished if needed."""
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
            self._animate_cat(self._cat_pos, self._exit_point(self._board.cat, previous))
        else:
            self._animate_cat(self._cat_pos, self._centers[self._board.cat])

    def leaveEvent(self, event: QEvent) -> None:
        """Clear the hover highlight."""
        self._set_hover(None)
        super().leaveEvent(event)

    # --- Coordinates --------------------------------------------------------

    def _to_field(self, pos: QPointF) -> QPointF:
        """Convert a widget point to 720×520 board coordinates."""
        rect = self.field_rect()
        if rect.isEmpty():
            return QPointF(-1, -1)
        return QPointF((pos.x() - rect.x()) * FIELD_WIDTH / rect.width(),
                       (pos.y() - rect.y()) * FIELD_HEIGHT / rect.height())

    def _cell_at(self, pos: QPointF) -> Key | None:
        """Nearest cell within its radius, or None."""
        point = self._to_field(pos)
        best, best_distance = None, HEX_STEP
        for key, center in self._centers.items():
            distance = math.hypot(point.x() - center.x(), point.y() - center.y())
            if distance <= best_distance:
                best, best_distance = key, distance
        return best

    def _exit_point(self, edge: Key, came_from: Key) -> QPointF:
        """Point beyond the city boundary where the cat runs from the edge cell.

        Of the directions with no neighboring cell, choose the one closest to the movement direction.
        """
        center = self._centers[edge]
        heading = center - self._centers[came_from]
        outside = [(dq, dr) for dq, dr in DIRECTIONS if (edge[0] + dq, edge[1] + dr) not in self._centers]
        dq, dr = max(outside or DIRECTIONS, key=lambda d: QPointF.dotProduct(_hex_offset(*d), heading))
        return center + _hex_offset(dq, dr) * CAT_EXIT_STEPS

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

    # --- Drawing ------------------------------------------------------------

    def _background_pixmap(self) -> QPixmap:
        ratio = self.devicePixelRatioF()
        if self._background is None or self._background.devicePixelRatioF() != ratio:
            self._background = self._render_background(ratio)
        return self._background

    def _render_background(self, ratio: float = 1.0) -> QPixmap:
        """Draw district boundaries, names, and "© OpenStreetMap contributors" on a transparent background."""
        pixmap = QPixmap(max(1, math.ceil(self.width() * ratio)), max(1, math.ceil(self.height() * ratio)))
        pixmap.setDevicePixelRatio(ratio)
        pixmap.fill(Qt.GlobalColor.transparent)

        painter = QPainter(pixmap)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setRenderHint(QPainter.RenderHint.TextAntialiasing)
        rect = self.field_rect()
        board = QPainterPath()
        board.addRoundedRect(rect, BOARD_RADIUS, BOARD_RADIUS)
        painter.setClipPath(board)
        painter.translate(rect.topLeft())
        painter.scale(rect.width() / FIELD_WIDTH, rect.height() / FIELD_HEIGHT)

        # District boundaries.
        painter.setPen(QPen(COLOR_DISTRICT, 1.0, Qt.PenStyle.SolidLine, Qt.PenCapStyle.FlatCap,
                            Qt.PenJoinStyle.RoundJoin))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        for line in self._map["district_lines"]:
            painter.drawPolyline(QPolygonF([QPointF(x, y) for x, y in line]))

        # District names in uppercase with letter spacing.
        font = QFont(self.font())
        font.setPixelSize(10)
        font.setWeight(QFont.Weight.DemiBold)
        font.setLetterSpacing(QFont.SpacingType.AbsoluteSpacing, 1.4)
        painter.setFont(font)
        painter.setPen(COLOR_LABEL)
        for district in self._map["districts"]:
            label = QRectF(district["x"] - 80, district["y"] - 8, 160, 16)
            painter.drawText(label, Qt.AlignmentFlag.AlignCenter, district["name"].upper())

        # OSM attribution.
        font = QFont(self.font())
        font.setPixelSize(10)
        painter.setFont(font)
        painter.setPen(COLOR_LABEL)
        painter.drawText(QRectF(0, 0, FIELD_WIDTH - 18, 508),
                         Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignBottom, self._map["attribution"])
        painter.end()
        return pixmap

    def _paint_cells(self, painter: QPainter) -> None:
        """Draw free, hovered, cat-occupied, and blocked cells as QPolygonF."""
        painter.setPen(Qt.PenStyle.NoPen)
        for key, polygon in self._polygons.items():
            if key in self._board.blocked:
                painter.setBrush(COLOR_BLOCKED)
            elif key == self._board.cat:
                painter.setBrush(COLOR_CAT_CELL)
            elif key == self._hover:
                painter.setBrush(COLOR_HOVER)
            else:
                painter.setBrush(COLOR_FREE)
            painter.drawPolygon(polygon)

    def _paint_route(self, painter: QPainter) -> None:
        """Draw the dotted cat path from board.route(), extending beyond the city boundary."""
        route = self._board.route()
        if len(route) < 2:
            return
        before_edge = route[-2]
        points = ([self._cat_pos] + [self._centers[key] for key in route[1:]]
                  + [self._exit_point(route[-1], before_edge)])
        pen = QPen(COLOR_ROUTE, ROUTE_WIDTH, Qt.PenStyle.CustomDashLine, Qt.PenCapStyle.RoundCap,
                   Qt.PenJoinStyle.RoundJoin)
        pen.setDashPattern([1 / ROUTE_WIDTH, 6 / ROUTE_WIDTH])  # Like stroke-dasharray: 1 6.
        painter.setPen(pen)
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawPolyline(QPolygonF(points))

    def _cat_rect(self) -> QRectF:
        """Cat drawing position in board coordinates."""
        return QRectF(self._cat_pos.x() - CAT_ANCHOR_X, self._cat_pos.y() - CAT_ANCHOR_Y, CAT_WIDTH, CAT_HEIGHT)

    def _paint_cat(self, painter: QPainter) -> None:
        """Cat from assets/cat_ragdoll.svg: tail sways and eyes blink."""
        self._cat.paint(painter, self._cat_rect(), self._clock.elapsed())

    # --- Animation ----------------------------------------------------------

    def _animate_cat(self, start: QPointF, end: QPointF) -> None:
        """Move the cat between cells or beyond the city boundary (CAT_MOVE_MS, with a slight bounce)."""
        self._animation.stop()
        self._animation.setStartValue(QPointF(start))
        self._animation.setEndValue(QPointF(end))
        self._animation.start()

    def _on_cat_moved(self, value: QPointF) -> None:
        self._cat_pos = QPointF(value)
        self.update()

    def _on_animation_finished(self) -> None:
        if self._escape_pending:
            self._escape_pending = False
            self.finished.emit(False, self._board.moves)

    def _update_cat(self) -> None:
        """Tail and eye animation frame: redraw only the area around the cat."""
        if self._animation.state() == QVariantAnimation.State.Running:
            return  # The board is already being redrawn during movement.
        rect = self.field_rect()
        scale = rect.width() / FIELD_WIDTH
        cat = self._cat_rect().adjusted(-4, -4, 4, 4)
        self.update(QRectF(rect.x() + cat.x() * scale, rect.y() + cat.y() * scale,
                           cat.width() * scale, cat.height() * scale).toAlignedRect())
