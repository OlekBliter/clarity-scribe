"""Click-to-open explanation card for a metric (replaces the plain dark tooltip)."""
from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QLabel, QVBoxLayout, QWidget

from src.app.ui import metrics
from src.app.ui.widgets.popover import Popover


def _label(text: str, object_name: str) -> QLabel:
    label = QLabel(text)
    label.setObjectName(object_name)
    label.setTextFormat(Qt.TextFormat.PlainText)
    label.setWordWrap(True)
    label.setFixedWidth(metrics.HINT_POPOVER_WIDTH)
    label.setMinimumHeight(label.heightForWidth(metrics.HINT_POPOVER_WIDTH))
    return label


class HintPopover(Popover):
    """Card with a title and a short explanation, opened below the anchor and aligned to its right edge."""

    def __init__(self, anchor: QWidget, title: str, text: str) -> None:
        super().__init__(anchor, "HintCard", align_right=True)
        layout = QVBoxLayout(self.card)
        layout.setContentsMargins(*(metrics.HINT_POPOVER_PADDING,) * 4)
        layout.setSpacing(metrics.SPACING_SMALL)
        layout.addWidget(_label(title, "HintTitle"))
        layout.addWidget(_label(text, "HintText"))
