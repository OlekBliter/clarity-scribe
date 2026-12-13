"""Recovery key page: save your key; it is shown only once.

    page = RecoveryKeyPage()
    page.set_key("ABCD-...")      # Show a new key and clear the checkbox.
    page.confirmed.connect(...)   # The doctor confirmed that the key was saved.

"Continue" is enabled only after checking "I have saved the key".
"""
from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import QTimer, Qt, Signal
from PySide6.QtWidgets import (QApplication, QCheckBox, QFileDialog, QHBoxLayout, QLabel,
                               QVBoxLayout, QWidget)

from src.app.ui import metrics, strings
from src.app.ui.widgets.buttons import outline_button, primary_button


class RecoveryKeyPage(QWidget):
    confirmed = Signal()
    resized = Signal()  # Page height changed (an error appeared or disappeared).

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self._key = ""
        col = QVBoxLayout(self)
        col.setContentsMargins(0, 0, 0, 0)
        col.setSpacing(metrics.SPACING)

        title = QLabel(strings.AUTH_KEY_TITLE)
        title.setObjectName("ScreenTitle")
        title.setWordWrap(True)
        text = QLabel(strings.AUTH_KEY_TEXT)
        text.setObjectName("Subtitle")
        text.setWordWrap(True)
        col.addWidget(title)
        col.addWidget(text)

        self._key_label = QLabel()
        self._key_label.setObjectName("RecoveryKey")
        self._key_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._key_label.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        col.addWidget(self._key_label)

        tools = QHBoxLayout()
        tools.setSpacing(metrics.SPACING)
        self._copy_btn = outline_button(strings.AUTH_KEY_COPY)
        self._copy_btn.clicked.connect(self._copy)
        self._save_btn = outline_button(strings.AUTH_KEY_SAVE)
        self._save_btn.clicked.connect(self._save)
        tools.addWidget(self._copy_btn)
        tools.addWidget(self._save_btn)
        tools.addStretch(1)
        col.addLayout(tools)

        self._error = QLabel()
        self._error.setObjectName("ErrorText")
        self._error.setWordWrap(True)
        self._error.hide()
        col.addWidget(self._error)

        self._check = QCheckBox(strings.AUTH_KEY_CONFIRM)
        self._check.setMinimumHeight(metrics.CHECKBOX_MIN_HEIGHT)
        self._check.toggled.connect(lambda on: self._continue.setEnabled(on))
        col.addWidget(self._check)

        self._continue = primary_button(strings.AUTH_KEY_CONTINUE)
        self._continue.setEnabled(False)
        self._continue.setDefault(True)
        self._continue.clicked.connect(self.confirmed.emit)
        col.addWidget(self._continue)

    def set_key(self, key: str) -> None:
        self._key = key
        self._key_label.setText(key)
        self._check.setChecked(False)
        self._error.hide()
        self.resized.emit()
        self._copy_btn.setText(strings.AUTH_KEY_COPY)
        self._save_btn.setText(strings.AUTH_KEY_SAVE)

    def clear_key(self) -> None:
        """Remove the key from the widget's memory after confirmation."""
        self._key = ""
        self._key_label.clear()

    def default_button(self):
        return self._continue

    def _flash(self, button, done_text: str, normal_text: str) -> None:
        button.setText(done_text)
        QTimer.singleShot(metrics.AUTH_FLASH_MS, lambda: button.setText(normal_text))

    def _copy(self) -> None:
        QApplication.clipboard().setText(self._key)
        self._flash(self._copy_btn, strings.AUTH_KEY_COPIED, strings.AUTH_KEY_COPY)

    def _save(self) -> None:
        path, _ = QFileDialog.getSaveFileName(
            self, strings.AUTH_KEY_SAVE_DIALOG, strings.AUTH_KEY_FILE_NAME,
            strings.AUTH_KEY_FILE_FILTER)
        if not path:
            return
        try:
            Path(path).write_text(strings.AUTH_KEY_FILE_TEXT.format(key=self._key), encoding="utf-8")
        except OSError:
            self._error.setText(strings.AUTH_KEY_SAVE_FAILED)
            self._error.show()
            self.resized.emit()
            return
        self._error.hide()
        self.resized.emit()
        self._flash(self._save_btn, strings.AUTH_KEY_SAVED, strings.AUTH_KEY_SAVE)
