"""Картка мінігри з рекордом, лічильником ходів і результатом партії."""
from __future__ import annotations

from PySide6.QtCore import Qt, QSettings
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QStackedLayout,
    QVBoxLayout,
    QWidget,
)

from src.app.ui import metrics, strings
from src.app.ui.errors import show_error
from src.app.ui.widgets.buttons import primary_button, secondary_button
from src.app.ui.widgets.hex_game.widget import HexGameWidget

_RECORD_KEY = "game/cat/record_moves"


class GameCard(QFrame):
    """Поле гри з ходами, персональним рекордом і карткою результату."""

    def __init__(self, parent=None, settings: QSettings | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("Card")
        self._settings = settings if settings is not None else QSettings("ClarityScribe", strings.APP_NAME)
        self._record = self._settings.value(_RECORD_KEY, 0, type=int)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(*(metrics.CARD_PADDING,) * 4)
        layout.setSpacing(metrics.SPACING)

        self.game = HexGameWidget(self)
        self._field_stack = QStackedLayout()
        self._field_stack.setStackingMode(QStackedLayout.StackingMode.StackAll)
        field_container = QWidget(self)
        field_container.setLayout(self._field_stack)
        self._field_stack.addWidget(self.game)
        self._result_overlay = self._build_result_overlay()
        self._field_stack.addWidget(self._result_overlay)
        self._result_overlay.hide()
        layout.addWidget(field_container, stretch=1)

        footer = QHBoxLayout()
        footer.setSpacing(metrics.SPACING)
        self.moves_label = QLabel()
        self.record_label = QLabel()
        footer.addWidget(self.moves_label)
        footer.addWidget(self.record_label)
        footer.addStretch(1)
        self.new_game_button = secondary_button(strings.GAME_NEW)
        self.new_game_button.clicked.connect(self.new_game)
        footer.addWidget(self.new_game_button)
        layout.addLayout(footer)

        self.game.moves_changed.connect(self._set_moves)
        self.game.finished.connect(self._show_result)
        self._set_moves(0)
        self._set_record_label()

    def new_game(self) -> None:
        """Почати нову партію та прибрати картку попереднього результату."""
        self._field_stack.setCurrentWidget(self.game)
        self._result_overlay.hide()
        self.game.new_game()

    def _build_result_overlay(self) -> QWidget:
        overlay = QWidget()
        outer = QVBoxLayout(overlay)
        outer.setContentsMargins(metrics.CARD_PADDING, metrics.CARD_PADDING,
                                 metrics.CARD_PADDING, metrics.CARD_PADDING)
        outer.addStretch(1)

        row = QHBoxLayout()
        row.addStretch(1)
        card = QFrame()
        card.setObjectName("Card")
        content = QVBoxLayout(card)
        content.setContentsMargins(*(metrics.CARD_PADDING,) * 4)
        content.setSpacing(metrics.SPACING)
        self._result_label = QLabel()
        self._result_label.setWordWrap(True)
        self._result_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        content.addWidget(self._result_label)
        self.play_again_button = primary_button(strings.GAME_PLAY_AGAIN)
        self.play_again_button.clicked.connect(self.new_game)
        content.addWidget(self.play_again_button)
        row.addWidget(card)
        row.addStretch(1)
        outer.addLayout(row)
        outer.addStretch(1)
        return overlay

    def _set_moves(self, moves: int) -> None:
        self.moves_label.setText(strings.GAME_MOVES.format(count=moves))

    def _set_record_label(self) -> None:
        if self._record:
            text = strings.GAME_RECORD.format(count=self._record)
        else:
            text = strings.GAME_RECORD_EMPTY
        self.record_label.setText(text)

    def _show_result(self, won: bool, moves: int) -> None:
        if won:
            if not self._record or moves < self._record:
                self._settings.setValue(_RECORD_KEY, moves)
                self._settings.sync()
                if self._settings.status() == QSettings.Status.NoError:
                    self._record = moves
                    self._set_record_label()
                else:
                    show_error(self, strings.GAME_RECORD_SAVE_FAILED)
            self._result_label.setText(strings.GAME_WON.format(count=moves))
        else:
            self._result_label.setText(strings.GAME_LOST)
        self._field_stack.setCurrentWidget(self._result_overlay)
        self._result_overlay.show()
