"""Mini-game card with the record, move counter, and game result."""
from __future__ import annotations

from PySide6.QtCore import QByteArray, QPoint, QPointF, QRectF, QSettings, QSize, Qt, QTimer
from PySide6.QtGui import QColor, QIcon, QImage, QPainter, QPainterPath, QPaintEvent, QPen, QPixmap, QRegion
from PySide6.QtSvg import QSvgRenderer
from PySide6.QtWidgets import (
    QFrame,
    QGraphicsDropShadowEffect,
    QHBoxLayout,
    QLabel,
    QSizePolicy,
    QStackedLayout,
    QVBoxLayout,
    QWidget,
)

from src.app.ui import strings
from src.app.ui.errors import show_error
from src.app.ui.widgets.buttons import primary_button
from src.app.ui.widgets.hex_game.widget import BOARD_RADIUS, HexGameWidget

_RECORD_KEY = "game/cat/record_moves"

GAME_CARD_PADDING = 12
GAME_CARD_SPACING = 10
RESULT_CARD_WIDTH = 280
WON_DELAY_MS = 120  # Pause before the win card so the player sees the final tile.

_COLOR_OK = QColor("#2ea868")
_COLOR_FAIL = QColor("#d6403a")
_OVERLAY_TINT = QColor(255, 255, 255, round(0.25 * 255))  # Slightly brighten the blurred board.
BLUR_FACTOR = 3  # Downscale factor before enlargement; larger values produce more blur.

_REFRESH_SVG = (b'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24"><path d="M20 11a8 8 0 1 0-2.3 5.7'
                b'M20 4v7h-7" fill="none" stroke="#ffffff" stroke-width="2.6" stroke-linecap="round" '
                b'stroke-linejoin="round"/></svg>')


def _svg_icon(svg: bytes, size: int) -> QIcon:
    """SVG icon drawn with extra padding for HiDPI."""
    renderer = QSvgRenderer(QByteArray(svg))
    pixmap = QPixmap(size * 3, size * 3)
    pixmap.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pixmap)
    renderer.render(painter)
    painter.end()
    pixmap.setDevicePixelRatio(3)
    return QIcon(pixmap)


def _plural_uk(count: int, forms: tuple[str, str, str]) -> str:
    """Ukrainian word form for a number: forms = (1 хід, 2–4 ходи, 5+ ходів)."""
    if count % 10 == 1 and count % 100 != 11:
        return forms[0]
    if 2 <= count % 10 <= 4 and not 12 <= count % 100 <= 14:
        return forms[1]
    return forms[2]


class StatusBadge(QWidget):
    """Round marker: green with a checkmark or red with a cross."""

    def __init__(self, ok: bool = True, size: int = 44, icon_size: int = 22, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._ok = ok
        self._icon_size = icon_size
        self.setFixedSize(size, size)

    def set_ok(self, ok: bool) -> None:
        self._ok = ok
        self.update()

    def paintEvent(self, event: QPaintEvent) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(_COLOR_OK if self._ok else _COLOR_FAIL)
        painter.drawEllipse(QRectF(self.rect()))
        # Center the icon in the 24×24 coordinate space and fit it to icon_size.
        scale = self._icon_size / 24
        painter.translate((self.width() - self._icon_size) / 2, (self.height() - self._icon_size) / 2)
        painter.scale(scale, scale)
        painter.setPen(QPen(QColor("#ffffff"), 2.6, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap,
                            Qt.PenJoinStyle.RoundJoin))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        path = QPainterPath()
        if self._ok:
            path.moveTo(5, 12.5)
            path.lineTo(10, 17)
            path.lineTo(19, 7)
        else:
            path.moveTo(7, 7)
            path.lineTo(17, 17)
            path.moveTo(17, 7)
            path.lineTo(7, 17)
        painter.drawPath(path)


class _StatChip(QFrame):
    """Value label pill, e.g. "Moves 3"."""

    def __init__(self, caption: str, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("GameChip")
        self.setFixedHeight(26)  # The QSS border-radius (13px) works only up to half the height.
        layout = QHBoxLayout(self)
        layout.setContentsMargins(11, 0, 11, 0)
        layout.setSpacing(6)
        layout.addWidget(QLabel(caption, objectName="GameChipCaption"))
        self.value = QLabel(objectName="GameChipValue")
        layout.addWidget(self.value)


class _ResultOverlay(QWidget):
    """Semi-transparent blurred overlay over the board, with a centered result card."""

    def __init__(self, game: HexGameWidget, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._game = game
        self._snapshot: QPixmap | None = None

        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        self.card = QFrame(objectName="GameResultCard")
        self.card.setMaximumWidth(RESULT_CARD_WIDTH)
        self.card.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Maximum)
        shadow = QGraphicsDropShadowEffect(self.card)
        shadow.setBlurRadius(40)
        shadow.setOffset(0, 12)
        shadow.setColor(QColor(20, 33, 27, round(0.2 * 255)))
        self.card.setGraphicsEffect(shadow)
        content = QVBoxLayout(self.card)
        content.setContentsMargins(18, 18, 18, 18)
        content.setSpacing(8)
        self.badge = StatusBadge()
        content.addWidget(self.badge, alignment=Qt.AlignmentFlag.AlignHCenter)
        self.title = QLabel(objectName="GameResultTitle")
        self.text = QLabel(objectName="GameResultText")
        for label in (self.title, self.text):
            label.setWordWrap(True)
            label.setAlignment(Qt.AlignmentFlag.AlignCenter)
            content.addWidget(label)
        self.play_again_button = primary_button(strings.GAME_PLAY_AGAIN)
        self.play_again_button.setObjectName("GameButton")
        content.addWidget(self.play_again_button, alignment=Qt.AlignmentFlag.AlignHCenter)
        outer.addWidget(self.card, alignment=Qt.AlignmentFlag.AlignCenter)

    def show_result(self, won: bool, moves: int) -> None:
        self.badge.set_ok(won)
        if won:
            self.title.setText(strings.GAME_WON_TITLE)
            self.text.setText(strings.GAME_WON_TEXT.format(count=moves, moves=_plural_uk(moves, strings.GAME_MOVE_FORMS)))
        else:
            self.title.setText(strings.GAME_LOST_TITLE)
            self.text.setText(strings.GAME_LOST_TEXT)
        self._snapshot = None
        self.show()
        self.raise_()

    def resizeEvent(self, event) -> None:
        self._snapshot = None
        self.card.setMaximumWidth(min(RESULT_CARD_WIDTH, round(self._game.field_rect().width() * 0.9)))
        super().resizeEvent(event)

    def paintEvent(self, event: QPaintEvent) -> None:
        rect = self._game.field_rect()
        if rect.isEmpty():
            return
        if self._snapshot is None:
            self._snapshot = self._blurred_field(rect)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        clip = QPainterPath()
        clip.addRoundedRect(rect, BOARD_RADIUS, BOARD_RADIUS)
        painter.setClipPath(clip)
        painter.drawPixmap(rect.topLeft(), self._snapshot)
        painter.fillRect(rect, _OVERLAY_TINT)

    def _blurred_field(self, rect: QRectF) -> QPixmap:
        """Capture the board on a white background and lightly blur it by shrinking and enlarging.

        The board is transparent, so empty pixels in the capture would be dark without a white background.
        """
        area = rect.toAlignedRect()
        ratio = self._game.devicePixelRatioF()
        shot = QImage(round(area.width() * ratio), round(area.height() * ratio),
                      QImage.Format.Format_ARGB32_Premultiplied)
        shot.setDevicePixelRatio(ratio)
        shot.fill(QColor("#ffffff"))
        # render() omits DrawWindowBackground; grab() would add a dark background under the transparent board.
        self._game.render(shot, QPoint(0, 0), QRegion(area), QWidget.RenderFlag.DrawChildren)
        size = shot.size()
        small = shot.scaled(max(1, size.width() // BLUR_FACTOR), max(1, size.height() // BLUR_FACTOR),
                            Qt.AspectRatioMode.IgnoreAspectRatio, Qt.TransformationMode.SmoothTransformation)
        blurred: QImage = small.scaled(size, Qt.AspectRatioMode.IgnoreAspectRatio,
                                       Qt.TransformationMode.SmoothTransformation)
        pixmap = QPixmap.fromImage(blurred)
        pixmap.setDevicePixelRatio(shot.devicePixelRatio())
        return pixmap


class GameCard(QFrame):
    """Game board with move count, personal record, and result card."""

    def __init__(self, parent=None, settings: QSettings | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("GameCard")
        self._settings = settings if settings is not None else QSettings("ClarityScribe", strings.APP_NAME)
        self._record = self._settings.value(_RECORD_KEY, 0, type=int)
        self._game_id = 0  # Prevent a deferred win card from appearing in a new game.

        layout = QVBoxLayout(self)
        layout.setContentsMargins(*(GAME_CARD_PADDING,) * 4)
        layout.setSpacing(GAME_CARD_SPACING)

        self.game = HexGameWidget(self)
        self._field_stack = QStackedLayout()
        self._field_stack.setStackingMode(QStackedLayout.StackingMode.StackAll)
        field_container = QWidget(self)
        field_container.setLayout(self._field_stack)
        self._field_stack.addWidget(self.game)
        self._result_overlay = _ResultOverlay(self.game)
        self._field_stack.addWidget(self._result_overlay)
        self._result_overlay.hide()
        self.play_again_button = self._result_overlay.play_again_button
        self.play_again_button.clicked.connect(self.new_game)
        layout.addWidget(field_container, stretch=1)

        footer = QHBoxLayout()
        footer.setSpacing(6)
        self._moves_chip = _StatChip(strings.GAME_MOVES_LABEL)
        self._record_chip = _StatChip(strings.GAME_RECORD_LABEL)
        footer.addWidget(self._moves_chip)
        footer.addWidget(self._record_chip)
        footer.addStretch(1)
        self.new_game_button = primary_button(strings.GAME_NEW)
        self.new_game_button.setObjectName("GameButton")
        self.new_game_button.setIcon(_svg_icon(_REFRESH_SVG, 14))
        self.new_game_button.setIconSize(QSize(14, 14))
        self.new_game_button.clicked.connect(self.new_game)
        footer.addWidget(self.new_game_button)
        layout.addLayout(footer)

        self.game.moves_changed.connect(self._set_moves)
        self.game.finished.connect(self._on_finished)
        self._set_moves(0)
        self._set_record_label()

    def new_game(self) -> None:
        """Start a new game and remove the previous result card."""
        self._game_id += 1
        self._field_stack.setCurrentWidget(self.game)
        self._result_overlay.hide()
        self.game.new_game()

    def _set_moves(self, moves: int) -> None:
        self._moves_chip.value.setText(str(moves))

    def _set_record_label(self) -> None:
        self._record_chip.value.setText(str(self._record) if self._record else strings.GAME_RECORD_EMPTY)

    def _on_finished(self, won: bool, moves: int) -> None:
        if won:
            self._save_record(moves)
            game_id = self._game_id
            QTimer.singleShot(WON_DELAY_MS, self, lambda: self._show_result(game_id, True, moves))
        else:
            self._show_result(self._game_id, False, moves)

    def _save_record(self, moves: int) -> None:
        if self._record and moves >= self._record:
            return
        self._settings.setValue(_RECORD_KEY, moves)
        self._settings.sync()
        if self._settings.status() == QSettings.Status.NoError:
            self._record = moves
            self._set_record_label()
        else:
            show_error(self, strings.GAME_RECORD_SAVE_FAILED)

    def _show_result(self, game_id: int, won: bool, moves: int) -> None:
        if game_id != self._game_id:
            return
        self._field_stack.setCurrentWidget(self._result_overlay)
        self._result_overlay.show_result(won, moves)
