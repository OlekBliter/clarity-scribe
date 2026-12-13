"""Application settings.

Facade methods used by this screen:
  get_settings()                                     current values, paths, and whether a key is saved
  save_settings(channels_swapped, language, llm_provider, api_key, show_game)
  test_llm_connection(provider, api_key)             runs in the background, ~10 s
  export_data(dest_path) / import_data(src_path)     database + audio backup, runs in the background

Opening parameters: see on_open in README_UI.md ("Routes" section).
"""
from __future__ import annotations

from datetime import date
from pathlib import Path
from typing import Any

from PySide6.QtCore import Qt, QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (
    QCheckBox,
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from src.app.ui import metrics, strings
from src.app.ui.router import Route
from src.app.ui.screens.base import BaseScreen
from src.app.ui.widgets.badge import Badge
from src.app.ui.widgets.buttons import outline_button, primary_button, secondary_button
from src.app.ui.widgets.select import Select
from src.app.ui.screens.settings.backup_widgets import (
    BackupActionRow,
    backup_note,
    confirm_import,
)



class SettingsScreen(BaseScreen):
    def __init__(self, facade, router, parent=None) -> None:
        super().__init__(facade, router, parent)
        self._channels_swapped = False
        self._has_saved_key = False
        self._provider_ids = ["gemini"]

        root = QVBoxLayout(self)
        root.setContentsMargins(*(metrics.CONTENT_MARGIN,) * 4)
        root.setSpacing(metrics.SPACING)

        # Keep the header outside the scroll area (as in screens/patients/screen.py).
        header = QHBoxLayout()
        title = QLabel(strings.SETTINGS_TITLE)
        title.setObjectName("ScreenTitle")
        header.addWidget(title)
        header.addStretch(1)
        root.addLayout(header)

        content = QVBoxLayout()
        content.setContentsMargins(0, 0, 0, 0)
        content.setSpacing(metrics.SPACING)
        content.setAlignment(Qt.AlignmentFlag.AlignTop)

        content.addWidget(self._build_audio_card())
        content.addWidget(self._build_game_card())
        content.addWidget(self._build_privacy_card())
        content.addWidget(self._build_storage_card())
        content.addWidget(self._build_backup_card())

        holder = QWidget()
        holder.setLayout(content)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QScrollArea.Shape.NoFrame)
        scroll.setWidget(holder)
        root.addWidget(scroll, stretch=1)

        actions = QHBoxLayout()
        actions.setSpacing(metrics.SPACING)
        actions.addStretch(1)

        self._reset_btn = secondary_button(strings.SETTINGS_RESET)
        self._reset_btn.clicked.connect(self._on_reset)
        actions.addWidget(self._reset_btn)

        self._save_btn = primary_button(strings.SETTINGS_SAVE)
        self._save_btn.clicked.connect(self._on_save)
        actions.addWidget(self._save_btn)

        root.addLayout(actions)

    def on_open(self, **params: Any) -> None:
        self._api_key_input.clear()
        self.call(self.facade.get_settings, on_success=self._apply_settings)

    def _apply_settings(self, data: dict) -> None:
        self._channels_swapped = bool(data["channels_swapped"])
        self._show_game_checkbox.setChecked(bool(data["show_game"]))
        self._update_channel_badges()
        self._provider_ids = list(data.get("providers") or ["gemini"])
        provider = str(data.get("llm_provider", "gemini")).lower()
        if provider in self._provider_ids:
            self._provider_combo.setCurrentIndex(self._provider_ids.index(provider))
        self._has_saved_key = bool(data["has_api_key"])
        self._api_key_input.setPlaceholderText(
            strings.SETTINGS_API_KEY_SAVED_PLACEHOLDER if self._has_saved_key
            else strings.SETTINGS_API_KEY_PLACEHOLDER)
        self._db_path_input.setText(data["db_path"])
        self._audio_path_input.setText(data["audio_dir"])

    def _current_provider(self) -> str:
        index = max(self._provider_combo.currentIndex(), 0)
        return self._provider_ids[min(index, len(self._provider_ids) - 1)]

    def _build_audio_card(self) -> QFrame:
        card = QFrame()
        card.setObjectName("Card")
        layout = QVBoxLayout(card)
        layout.setContentsMargins(*(metrics.CARD_PADDING,) * 4)
        layout.setSpacing(metrics.SPACING)

        title = QLabel(strings.SETTINGS_CARD_AUDIO)
        title.setObjectName("CardTitle")
        layout.addWidget(title)

        layout.addWidget(QLabel(strings.SETTINGS_CHANNELS_LABEL))
        badges_row = QHBoxLayout()
        badges_row.setSpacing(metrics.SPACING)

        self._channel_0_badge = Badge()
        self._channel_1_badge = Badge()
        self._update_channel_badges()

        badges_row.addWidget(self._channel_0_badge)
        badges_row.addWidget(self._channel_1_badge)

        self._swap_channels_btn = outline_button(strings.SETTINGS_SWAP_CHANNELS)
        self._swap_channels_btn.clicked.connect(self._on_swap_channels)
        badges_row.addWidget(self._swap_channels_btn)

        badges_row.addStretch(1)
        layout.addLayout(badges_row)

        layout.addWidget(QLabel(strings.SETTINGS_LANGUAGE_LABEL))
        self._language_combo = Select()
        self._language_combo.addItem(strings.SETTINGS_LANGUAGE_UK)
        layout.addWidget(self._language_combo)

        input_note = QLabel(strings.SETTINGS_INPUT_NOTE)
        input_note.setObjectName("Muted")
        input_note.setWordWrap(True)
        layout.addWidget(input_note)

        return card

    def _build_game_card(self) -> QFrame:
        card = QFrame()
        card.setObjectName("Card")
        layout = QVBoxLayout(card)
        layout.setContentsMargins(*(metrics.CARD_PADDING,) * 4)
        layout.setSpacing(metrics.SPACING)

        title = QLabel(strings.SETTINGS_CARD_GAME)
        title.setObjectName("CardTitle")
        layout.addWidget(title)

        self._show_game_checkbox = QCheckBox(strings.SETTINGS_SHOW_GAME)
        self._show_game_checkbox.setChecked(True)
        layout.addWidget(self._show_game_checkbox)
        return card

    def _build_privacy_card(self) -> QFrame:
        card = QFrame()
        card.setObjectName("Card")
        layout = QVBoxLayout(card)
        layout.setContentsMargins(*(metrics.CARD_PADDING,) * 4)
        layout.setSpacing(metrics.SPACING)

        title = QLabel(strings.SETTINGS_CARD_PRIVACY)
        title.setObjectName("CardTitle")
        layout.addWidget(title)

        anon_row = QHBoxLayout()
        anon_row.setSpacing(metrics.SPACING)
        anon_row.addWidget(QLabel(strings.SETTINGS_ANONYMIZATION_LABEL))
        anon_row.addWidget(Badge(strings.SETTINGS_ANONYMIZATION_BADGE, variant="success"))
        anon_row.addStretch(1)
        layout.addLayout(anon_row)

        layout.addWidget(QLabel(strings.SETTINGS_LLM_PROVIDER_LABEL))
        self._provider_combo = Select()
        self._provider_combo.addItems(list(strings.SETTINGS_LLM_PROVIDERS.values()))
        layout.addWidget(self._provider_combo)

        layout.addWidget(QLabel(strings.SETTINGS_API_KEY_LABEL))
        api_row = QHBoxLayout()
        api_row.setSpacing(metrics.SPACING)

        self._api_key_input = QLineEdit()
        self._api_key_input.setPlaceholderText(strings.SETTINGS_API_KEY_PLACEHOLDER)
        self._api_key_input.setEchoMode(QLineEdit.EchoMode.Password)
        api_row.addWidget(self._api_key_input, stretch=1)

        self._test_conn_btn = outline_button(strings.SETTINGS_TEST_CONNECTION)
        self._test_conn_btn.clicked.connect(self._on_test_connection)
        api_row.addWidget(self._test_conn_btn)
        layout.addLayout(api_row)

        return card

    def _build_storage_card(self) -> QFrame:
        card = QFrame()
        card.setObjectName("Card")
        layout = QVBoxLayout(card)
        layout.setContentsMargins(*(metrics.CARD_PADDING,) * 4)
        layout.setSpacing(metrics.SPACING)

        title = QLabel(strings.SETTINGS_CARD_STORAGE)
        title.setObjectName("CardTitle")
        layout.addWidget(title)

        layout.addWidget(QLabel(strings.SETTINGS_DB_PATH_LABEL))
        db_row = QHBoxLayout()
        db_row.setSpacing(metrics.SPACING)

        self._db_path_input = QLineEdit()
        self._db_path_input.setReadOnly(True)
        db_row.addWidget(self._db_path_input, stretch=1)

        open_db_btn = outline_button(strings.SETTINGS_OPEN_FOLDER)
        open_db_btn.clicked.connect(lambda: self._open_folder(Path(self._db_path_input.text()).parent))
        db_row.addWidget(open_db_btn)
        layout.addLayout(db_row)

        layout.addWidget(QLabel(strings.SETTINGS_AUDIO_PATH_LABEL))
        audio_row = QHBoxLayout()
        audio_row.setSpacing(metrics.SPACING)

        self._audio_path_input = QLineEdit()
        self._audio_path_input.setReadOnly(True)
        audio_row.addWidget(self._audio_path_input, stretch=1)

        open_audio_btn = outline_button(strings.SETTINGS_OPEN_FOLDER)
        open_audio_btn.clicked.connect(lambda: self._open_folder(Path(self._audio_path_input.text())))
        audio_row.addWidget(open_audio_btn)
        layout.addLayout(audio_row)

        encryption_note = QLabel(strings.SETTINGS_ENCRYPTION_NOTE)
        encryption_note.setObjectName("Muted")
        encryption_note.setWordWrap(True)
        layout.addWidget(encryption_note)

        return card

    def _build_backup_card(self) -> QFrame:
        card = QFrame()
        card.setObjectName("Card")
        layout = QVBoxLayout(card)
        layout.setContentsMargins(*(metrics.CARD_PADDING,) * 4)
        layout.setSpacing(metrics.SPACING)

        title = QLabel(strings.SETTINGS_CARD_BACKUP)
        title.setObjectName("CardTitle")
        layout.addWidget(title)

        export_row = BackupActionRow("export", strings.SETTINGS_EXPORT_TITLE,
                                     strings.SETTINGS_EXPORT_HINT, strings.SETTINGS_EXPORT)
        self._export_btn = export_row.button
        self._export_btn.clicked.connect(self._on_export)
        layout.addWidget(export_row)

        import_row = BackupActionRow("import", strings.SETTINGS_IMPORT_TITLE,
                                     strings.SETTINGS_IMPORT_HINT, strings.SETTINGS_IMPORT)
        self._import_btn = import_row.button
        self._import_btn.clicked.connect(self._on_import)
        layout.addWidget(import_row)

        layout.addWidget(backup_note())

        return card

    def _update_channel_badges(self) -> None:
        if self._channels_swapped:
            ch0_role, ch0_variant = strings.SETTINGS_ROLE_PATIENT, "neutral"
            ch1_role, ch1_variant = strings.SETTINGS_ROLE_DOCTOR, "info"
        else:
            ch0_role, ch0_variant = strings.SETTINGS_ROLE_DOCTOR, "info"
            ch1_role, ch1_variant = strings.SETTINGS_ROLE_PATIENT, "neutral"

        self._channel_0_badge.setText(strings.SETTINGS_CHANNEL_FMT.format(index=0, role=ch0_role))
        self._channel_0_badge.set_variant(ch0_variant)

        self._channel_1_badge.setText(strings.SETTINGS_CHANNEL_FMT.format(index=1, role=ch1_role))
        self._channel_1_badge.set_variant(ch1_variant)

    def _on_swap_channels(self) -> None:
        self._channels_swapped = not self._channels_swapped
        self._update_channel_badges()

    def _open_folder(self, folder: Path) -> None:
        if not (folder.is_dir() and QDesktopServices.openUrl(QUrl.fromLocalFile(str(folder)))):
            self.window().toast.show_message(strings.SETTINGS_FOLDER_MISSING)

    def _on_test_connection(self) -> None:
        self._test_conn_btn.setEnabled(False)
        self._test_conn_btn.setText(strings.SETTINGS_CONN_CHECKING)
        self.call(self.facade.test_llm_connection, self._current_provider(),
                  self._api_key_input.text().strip(),
                  on_success=self._on_connection_result, on_error=self._on_connection_error)

    def _restore_test_button(self) -> None:
        self._test_conn_btn.setEnabled(True)
        self._test_conn_btn.setText(strings.SETTINGS_TEST_CONNECTION)

    def _on_connection_result(self, result: dict) -> None:
        self._restore_test_button()
        text = result["message"]
        if result["ok"] and result.get("latency_ms") is not None:
            text = strings.SETTINGS_CONN_OK_FMT.format(message=text, ms=result["latency_ms"])
        self.window().toast.show_message(text)

    def _on_connection_error(self, exc: BaseException) -> None:
        self._restore_test_button()
        self._default_error(exc)

    def _on_reset(self) -> None:
        """Reset the form to default values; the facade changes only after "Save"."""
        self._channels_swapped = False
        self._show_game_checkbox.setChecked(True)
        self._update_channel_badges()
        self._language_combo.setCurrentIndex(0)
        self._provider_combo.setCurrentIndex(0)
        self._api_key_input.clear()
        self.window().toast.show_message(strings.SETTINGS_RESET_DONE)

    def _on_save(self) -> None:
        self._save_btn.setEnabled(False)
        key = self._api_key_input.text().strip() or None  # An empty key means "leave unchanged".
        self.call(self.facade.save_settings, self._channels_swapped, "uk",
                  self._current_provider(), key, self._show_game_checkbox.isChecked(),
                  on_success=self._on_saved, on_error=self._on_save_error)

    def _on_saved(self, _result) -> None:
        self._save_btn.setEnabled(True)
        self.window().toast.show_message(strings.SETTINGS_SAVED)
        self.on_open()  # Reload to refresh the saved-key indicator and paths.

    def _on_save_error(self, exc: BaseException) -> None:
        self._save_btn.setEnabled(True)
        self._default_error(exc)

    # ------------------------------------------------------------------ backup

    def _set_backup_busy(self, busy: bool, button=None) -> None:
        """Disable both buttons during the operation; show "Please wait..." on the active one."""
        self._export_btn.setEnabled(not busy)
        self._import_btn.setEnabled(not busy)
        self._export_btn.setText(strings.SETTINGS_EXPORT)
        self._import_btn.setText(strings.SETTINGS_IMPORT)
        if busy and button is not None:
            button.setText(strings.SETTINGS_BACKUP_BUSY)

    def _on_export(self) -> None:
        default = Path.home() / strings.SETTINGS_EXPORT_FILENAME.format(date=date.today().isoformat())
        path, _ = QFileDialog.getSaveFileName(
            self, strings.SETTINGS_EXPORT_DIALOG, str(default), strings.SETTINGS_BACKUP_FILTER)
        if not path:
            return
        if not path.lower().endswith(".zip"):
            path += ".zip"
        self._set_backup_busy(True, self._export_btn)
        self.call(self.facade.export_data, path,
                  on_success=self._on_exported, on_error=self._on_backup_error)

    def _on_exported(self, result: dict) -> None:
        self._set_backup_busy(False)
        text = strings.SETTINGS_EXPORT_DONE_FMT.format(**result)
        if result.get("missing_audio"):
            text += strings.SETTINGS_EXPORT_MISSING_FMT.format(missing=result["missing_audio"])
        self.window().toast.show_message(text)

    def _on_import(self) -> None:
        path, _ = QFileDialog.getOpenFileName(
            self, strings.SETTINGS_IMPORT_DIALOG, str(Path.home()), strings.SETTINGS_BACKUP_FILTER)
        if not path:
            return
        # Validate the file first so an unrelated ZIP is rejected before asking to replace data.
        self._set_backup_busy(True, self._import_btn)
        self.call(self.facade.inspect_backup, path,
                  on_success=lambda info: self._confirm_import(path, info),
                  on_error=self._on_backup_error)

    def _confirm_import(self, path: str, info: dict) -> None:
        self._set_backup_busy(False)
        if not confirm_import(self, path, info):
            return
        self._set_backup_busy(True, self._import_btn)
        self.call(self.facade.import_data, path,
                  on_success=self._on_imported, on_error=self._on_backup_error)

    def _on_imported(self, result: dict) -> None:
        self._set_backup_busy(False)
        self.window().toast.show_message(strings.SETTINGS_IMPORT_DONE_FMT.format(**result))
        self.router.go_root(Route.PATIENTS)  # Clear history so screens reload the new data.

    def _on_backup_error(self, exc: BaseException) -> None:
        self._set_backup_busy(False)
        self._default_error(exc)
