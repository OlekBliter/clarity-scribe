"""QSS loading. The only place where the theme is applied."""
from __future__ import annotations

import logging
from pathlib import Path

from PySide6.QtWidgets import QApplication

QSS_PATH = Path(__file__).parent / "theme.qss"  # relative to this file, not the working directory
log = logging.getLogger(__name__)


def load_theme(app: QApplication) -> None:
    if not QSS_PATH.exists():
        log.warning("theme.qss не знайдено: %s", QSS_PATH)
        return
    app.setStyleSheet(QSS_PATH.read_text(encoding="utf-8"))
