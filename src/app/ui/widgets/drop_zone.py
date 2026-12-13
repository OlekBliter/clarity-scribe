"""File selection area: drag and drop or the "Add file" button.

Signals:
    file_selected(path)   a file was selected (file path)
    file_cleared()        the doctor clicked "Delete"

The area is highlighted only while a file is dragged over it. After a file is added,
it becomes a compact card (name, metadata line, "Delete"); another file cannot be
added by either drag and drop or button until the current one is deleted.
    file_rejected(text)   the file is invalid (text for Toast)

Run separately to preview:  python -m src.app.ui.widgets.drop_zone
"""
from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import QFileDialog, QFrame, QHBoxLayout, QLabel, QVBoxLayout, QWidget

from src.app.ui import metrics, strings
from src.app.ui.qt_helpers import repolish
from src.app.ui.widgets.buttons import danger_button, outline_button


class DropZone(QFrame):
    file_selected = Signal(str)
    file_cleared = Signal()
    file_rejected = Signal(str)

    def __init__(self, extensions: tuple[str, ...] = (".wav",), parent=None) -> None:
        super().__init__(parent)
        self.setObjectName("DropZone")
        self.setAcceptDrops(True)
        self._extensions = tuple(e.lower() for e in extensions)
        self._path: str | None = None
        self._match_height = 0  # Match the height of the adjacent card.

        layout = QVBoxLayout(self)
        layout.setContentsMargins(*(metrics.CARD_PADDING,) * 4)
        layout.setSpacing(metrics.SPACING)

        # Empty state: a large dashed area with a centered hint and button.
        layout.addStretch(1)
        self._title = QLabel(strings.DROPZONE_TITLE)
        self._title.setObjectName("CardTitle")
        self._title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._hint = QLabel(strings.DROPZONE_HINT)
        self._hint.setObjectName("Muted")
        self._hint.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._pick = outline_button(strings.DROPZONE_BUTTON)
        self._pick.clicked.connect(self._choose_file)
        layout.addWidget(self._title)
        layout.addWidget(self._hint)
        layout.addWidget(self._pick, alignment=Qt.AlignmentFlag.AlignCenter)

        # File-added state: compact card with "name + size · duration · language | Delete".
        self._file_row = QWidget()
        row = QHBoxLayout(self._file_row)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(metrics.SPACING)
        text = QVBoxLayout()
        text.setSpacing(metrics.SPACING_SMALL)
        self._file_name = QLabel()
        self._file_name.setObjectName("CardTitle")
        self._file_meta = QLabel()
        self._file_meta.setObjectName("Muted")
        text.addWidget(self._file_name)
        text.addWidget(self._file_meta)
        clear_btn = danger_button(strings.DROPZONE_CLEAR)
        clear_btn.clicked.connect(self.clear)
        row.addLayout(text, stretch=1)
        row.addWidget(clear_btn, alignment=Qt.AlignmentFlag.AlignVCenter)
        layout.addWidget(self._file_row)
        layout.addStretch(1)
        self._show_empty_state()

    # ---- public API ----
    @property
    def path(self) -> str | None:
        return self._path

    def clear(self) -> None:
        if self._path is None:
            return
        self._path = None
        self._show_empty_state()
        self.file_cleared.emit()

    def set_meta(self, text: str) -> None:
        """Set the file card's second line (size, duration, language); called by the screen."""
        self._file_meta.setText(text)

    def match_height(self, height: int) -> None:
        """Set the area's minimum height (e.g. to match the adjacent processing card); 0 disables it."""
        self._match_height = height
        self._apply_min_height()

    def _apply_min_height(self) -> None:
        own = 0 if self._path else metrics.DROPZONE_MIN_HEIGHT
        self.setMinimumHeight(max(own, self._match_height))

    def _set_filled(self, filled: bool) -> None:
        self.setProperty("filled", "true" if filled else "false")
        self._apply_min_height()
        repolish(self)

    def _show_empty_state(self) -> None:
        self._title.show()
        self._hint.show()
        self._pick.show()
        self._file_row.hide()
        self._set_filled(False)
        self._set_drag_active(False)

    def _show_file_state(self) -> None:
        self._title.hide()
        self._hint.hide()
        self._pick.hide()
        self._file_name.setText(Path(self._path).name if self._path else "")
        self._file_meta.setText("")
        self._file_row.show()
        self._set_filled(True)

    # ---- file selection ----
    def _choose_file(self) -> None:
        masks = " ".join(f"*{ext}" for ext in self._extensions)
        path, _ = QFileDialog.getOpenFileName(
            self, strings.DROPZONE_DIALOG_TITLE, "", f"{strings.DROPZONE_FILTER} ({masks})")
        if path and self._path is None:
            self._accept(path)

    def _accept(self, path: str) -> bool:
        if Path(path).suffix.lower() not in self._extensions:
            self.file_rejected.emit(
                strings.DROPZONE_BAD_TYPE.format(types=", ".join(self._extensions)))
            return False
        self._path = path
        self._show_file_state()
        self.file_selected.emit(path)
        return True

    # ---- drag-and-drop ----
    def _set_drag_active(self, active: bool) -> None:
        self.setProperty("dragActive", "true" if active else "false")
        repolish(self)

    def dragEnterEvent(self, event) -> None:  # noqa: N802 (Qt API)
        urls = event.mimeData().urls()
        if self._path is None and urls and urls[0].isLocalFile():
            self._set_drag_active(True)
            event.acceptProposedAction()
        else:
            event.ignore()

    def dragLeaveEvent(self, event) -> None:  # noqa: N802 (Qt API)
        self._set_drag_active(False)
        event.accept()

    def dropEvent(self, event) -> None:  # noqa: N802 (Qt API)
        self._set_drag_active(False)
        urls = event.mimeData().urls()
        if self._path is None and urls and urls[0].isLocalFile():
            self._accept(urls[0].toLocalFile())
            event.acceptProposedAction()


if __name__ == "__main__":
    import sys

    from PySide6.QtWidgets import QApplication

    from src.app.ui.theme.loader import load_theme

    app = QApplication(sys.argv)
    load_theme(app)
    zone = DropZone()
    zone.file_selected.connect(lambda p: print("обрано:", p))
    zone.file_cleared.connect(lambda: print("скасовано"))
    zone.file_rejected.connect(lambda t: print("відхилено:", t))
    zone.resize(460, 240)
    zone.show()
    raise SystemExit(app.exec())
