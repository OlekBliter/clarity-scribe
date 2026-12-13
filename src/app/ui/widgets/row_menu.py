"""A "⋯" button with an action menu for a list row (patient, session).

    RowMenuButton([(strings.ROW_MENU_DELETE, self._delete)])

Menu items are red (QMenu#RowMenu in theme.qss). Destructive actions handle
their own confirmation (see confirm.py); the menu only calls the callback.
"""
from __future__ import annotations

from typing import Callable

from PySide6.QtCore import QPoint, Qt
from PySide6.QtWidgets import QMenu

from src.app.ui import strings
from src.app.ui.widgets.action_icon import ActionIcon


class RowMenuButton(ActionIcon):
    def __init__(self, actions: list[tuple[str, Callable[[], None]]], parent=None) -> None:
        super().__init__("more", strings.ROW_MENU_TOOLTIP, parent)
        self._actions = actions
        self.clicked.connect(self._open_menu)

    def set_actions(self, actions: list[tuple[str, Callable[[], None]]]) -> None:
        """Set menu items later (when the view creates the button but the screen provides the actions)."""
        self._actions = actions

    def _open_menu(self) -> None:
        menu = QMenu(self)
        menu.setObjectName("RowMenu")
        # Transparent background without the system shadow; otherwise the menu corners cannot be rounded.
        menu.setWindowFlags(menu.windowFlags() | Qt.WindowType.FramelessWindowHint
                            | Qt.WindowType.NoDropShadowWindowHint)
        menu.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        for text, callback in self._actions:
            menu.addAction(text, callback)
        menu.exec(self.mapToGlobal(QPoint(0, self.height())))
