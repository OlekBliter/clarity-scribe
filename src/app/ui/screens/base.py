"""Base screen class: facade, router, and safe background facade calls."""
from __future__ import annotations

from typing import Any, Callable

from PySide6.QtWidgets import QWidget

from src.app.ui.errors import show_error
from src.app.ui.router import Router
from src.app.workers.facade_worker import run_async


class BaseScreen(QWidget):
    def __init__(self, facade, router: Router, parent=None) -> None:
        super().__init__(parent)
        self.facade = facade
        self.router = router

    def on_open(self, **params: Any) -> None:
        """Called by the router whenever the screen is shown."""

    def call(self, fn: Callable[..., Any], *args: Any,
             on_success: Callable[[Any], None],
             on_error: Callable[[BaseException], None] | None = None) -> None:
        """Call a facade method in a thread. Without on_error, errors are shown in a Toast."""
        run_async(fn, *args, owner=self, on_success=on_success,
                  on_error=on_error or self._default_error)

    def _default_error(self, exc: BaseException) -> None:
        show_error(self, exc)
