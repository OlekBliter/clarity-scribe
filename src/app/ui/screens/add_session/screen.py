"""Add Session screen (layout 5).

Facade:
    next_session_number(patient_id)             number for the "Session Number" field
    add_session(patient_id, wav, "uk", "YYYY-MM-DD") -> session_id
    process_session(session_id, on_progress)    in PipelineWorker (long-running, synchronous)
    get_processing_state(session_id)            stage states for StageList
    get_patient_profile(patient_id)             name only, for breadcrumbs

Route: ADD_SESSION(patient_id [, session_id]).
  without session_id: form for adding a recording;
  with session_id: processing screen for an existing session.

The processing screen is driven by state, not flags:
  running       (worker's own flag): stages, no buttons;
  failed or interrupted: resume with the saved WAV or replace it after confirmation.
"""
from __future__ import annotations

import logging
from pathlib import Path
from typing import Any

from PySide6.QtCore import QDate, Qt, QTimer
from PySide6.QtWidgets import (QFrame, QGridLayout, QHBoxLayout, QLabel, QScrollArea,
                               QSizePolicy, QStackedWidget, QVBoxLayout, QWidget)

from src.app.ui import audio_meta, metrics, strings
from src.app.ui.errors import show_error
from src.app.ui.router import Route
from src.app.ui.screens.base import BaseScreen
from src.app.ui.widgets.confirm import confirm_destructive
from src.app.ui.widgets.breadcrumb import Breadcrumb
from src.app.ui.widgets.buttons import primary_button, secondary_button
from src.app.ui.widgets.drop_zone import DropZone
from src.app.ui.widgets.file_info import file_meta
from src.app.ui.widgets.stage_list import StageList
from src.app.ui.widgets.date_field import DateField
from src.app.ui.widgets.select import Select
from src.app.workers.pipeline_worker import PipelineWorker
from src.app.ui.widgets.action_icon import ActionIcon
from src.app.ui.widgets.game_card import GAME_CARD_PADDING, GameCard, StatusBadge

log = logging.getLogger(__name__)
_ISO_DATE = "yyyy-MM-dd"


class AddSessionScreen(BaseScreen):
    def __init__(self, facade, router, parent=None) -> None:
        super().__init__(facade, router, parent)
        self._patient_id: str | None = None
        self._session_id: str | None = None
        self._worker: PipelineWorker | None = None
        self._pipeline_active = False  # From worker start until its signal (main thread).
        self._registering = False
        self._replacing = False
        self._patient_name = ""
        self._generation = 0
        self._state_request = 0        # Ignore stale state responses.
        self._game_file_request = 0
        self._game_file_path: str | None = None
        self._game_mode = False
        self._game_completed = False
        self._game_side_width: int | None = None
        self._show_game = True
        self._game_settings_loaded = False
        self._game_settings_pending = False
        self._game_settings_request = 0

        root = QVBoxLayout(self)
        root.setContentsMargins(*(metrics.CONTENT_MARGIN,) * 4)
        root.setSpacing(metrics.SPACING)
        self._crumb = Breadcrumb()
        title = QLabel(strings.ADD_TITLE)
        title.setObjectName("ScreenTitle")
        top = QHBoxLayout()
        top.setSpacing(metrics.SPACING)
        back = ActionIcon("back", strings.BACK)
        back.clicked.connect(self.router.back)
        top.addWidget(back)
        top.addWidget(self._crumb, alignment=Qt.AlignmentFlag.AlignVCenter)
        top.addStretch(1)
        root.addLayout(top)
        root.addWidget(title)

        # Put "Session #N" above both columns so the file area and stages align.
        self._number = QLabel()
        self._number.setObjectName("SectionTitle")
        root.addWidget(self._number)

        # Responsive 4-cell grid: in a wide window,
        #   [ file area ][ stages ]   then   [ language · date ][ buttons ]  (buttons aligned with fields),
        # while a narrow window uses one column. Vertical scrolling only.
        content = QWidget()
        self._wide = True
        self._form_hidden = False   # An existing or interrupted session is open: stages only.
        self._side_visible = False
        self._grid = QGridLayout(content)
        self._grid.setContentsMargins(0, 0, 0, 0)
        self._grid.setSpacing(metrics.SPACING)
        self._build_form()
        self._build_side()
        self._build_game_widgets(content)
        self._relayout()
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        scroll.setWidget(content)
        root.addWidget(scroll, stretch=1)

    # ------------------------------------------------------------ responsive layout
    def _relayout(self) -> None:
        g = self._grid
        top, bottom = Qt.AlignmentFlag.AlignTop, Qt.AlignmentFlag.AlignBottom
        for w in (self._drop, self._controls, self._stages, self._actions,
                  self._game_area, self._processing_file_card):
            g.removeWidget(w)
        for i in range(5):
            g.setRowStretch(i, 0)
        for i in range(2):
            g.setColumnStretch(i, 0)
            g.setColumnMinimumWidth(i, 0)
        if self._game_mode:
            panel = self._game_panel_width()
            self._game_side_width = panel
            self._game_area.setVisible(True)
            self._processing_file_card.setVisible(True)
            self._drop.hide()
            self._controls.hide()
            self._stages.show()
            self._actions.hide()
            self._game_area.setMinimumWidth(0)
            self._processing_file_card.setFixedWidth(panel)
            self._stages.setFixedWidth(panel)
            g.addWidget(self._game_area, 0, 0, 2, 1)
            g.addWidget(self._processing_file_card, 0, 1, alignment=top)
            g.addWidget(self._stages, 1, 1, alignment=top)
            g.setColumnStretch(0, 1)
            g.setColumnMinimumWidth(1, panel)
            g.setRowStretch(0, 0)
            g.setRowStretch(1, 1)
        else:
            self._game_area.hide()
            self._processing_file_card.hide()
            panel = metrics.STAGES_PANEL_WIDTH
        if not self._game_mode and self._wide and not self._form_hidden:
            g.addWidget(self._drop, 0, 0, alignment=top)
            g.addWidget(self._stages, 0, 1, alignment=top)
            g.addWidget(self._controls, 1, 0, alignment=bottom)
            g.addWidget(self._actions, 1, 1, alignment=bottom)
            g.setColumnStretch(0, 1)
            g.setColumnMinimumWidth(0, metrics.ADD_FORM_MIN_WIDTH)
            g.setColumnMinimumWidth(1, panel if self._side_visible else 0)
        elif not self._game_mode and self._wide:
            g.addWidget(self._stages, 0, 0, alignment=top)
            g.addWidget(self._actions, 1, 0, alignment=top)
            g.setColumnMinimumWidth(0, panel)
            g.setColumnStretch(1, 1)
        elif not self._game_mode:
            g.addWidget(self._drop, 0, 0, alignment=top)
            g.addWidget(self._controls, 1, 0, alignment=top)
            g.addWidget(self._stages, 2, 0, alignment=top)
            g.addWidget(self._actions, 3, 0, alignment=top)
            g.setColumnStretch(0, 1)
        if not self._game_mode:
            g.setRowStretch(4, 1)
        if not self._game_mode:
            for w in (self._stages, self._actions):
                if self._wide:
                    w.setFixedWidth(panel)
                else:
                    w.setMinimumWidth(0)
                    w.setMaximumWidth(16777215)
        QTimer.singleShot(0, self._sync_drop_height)
        QTimer.singleShot(0, self._sync_game_area)

    def _update_layout_mode(self) -> None:
        if self._game_mode:
            if self._game_panel_width() != self._game_side_width:
                self._relayout()
            else:
                self._sync_game_area()
            return
        need = (metrics.ADD_FORM_MIN_WIDTH + metrics.SPACING + metrics.STAGES_PANEL_WIDTH
                + 2 * metrics.CONTENT_MARGIN)
        wide = self.width() >= need
        if wide != self._wide:
            self._wide = wide
            self._relayout()

    def _sync_drop_height(self) -> None:
        """Match the file area's height to the stages card when they are side by side."""
        if not self._game_mode and self._wide and self._side_visible and not self._form_hidden:
            self._drop.match_height(self._stages.sizeHint().height())
        else:
            self._drop.match_height(0)

    def _build_game_widgets(self, parent: QWidget) -> None:
        self._game_area = QStackedWidget(parent)
        self._game_area.setMinimumSize(0, 0)
        self._game_area.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Ignored)
        self._game_card = GameCard(self._game_area)
        self._game_area.addWidget(self._game_card)

        too_small = QFrame()
        too_small.setObjectName("GameCard")
        too_small_layout = QVBoxLayout(too_small)
        too_small_layout.setContentsMargins(20, 20, 20, 20)
        message = QLabel(strings.GAME_TOO_SMALL)
        message.setObjectName("GameMessage")
        message.setWordWrap(True)
        message.setAlignment(Qt.AlignmentFlag.AlignCenter)
        too_small_layout.addWidget(message)
        self._game_area.addWidget(too_small)

        completed = QFrame()
        completed.setObjectName("GameCard")
        completed_layout = QVBoxLayout(completed)
        completed_layout.setContentsMargins(20, 20, 20, 20)
        completed_layout.setSpacing(8)
        completed_layout.setAlignment(Qt.AlignmentFlag.AlignCenter)
        completed_layout.addWidget(StatusBadge(ok=True, icon_size=26), alignment=Qt.AlignmentFlag.AlignCenter)
        completed_title = QLabel(strings.GAME_COMPLETED)
        completed_title.setObjectName("GameDoneTitle")
        completed_layout.addWidget(completed_title, alignment=Qt.AlignmentFlag.AlignCenter)
        completed_text = QLabel(strings.GAME_COMPLETED_TEXT)
        completed_text.setObjectName("GameMessage")
        completed_text.setWordWrap(True)
        completed_text.setAlignment(Qt.AlignmentFlag.AlignCenter)
        completed_layout.addWidget(completed_text)
        open_note = primary_button(strings.GAME_OPEN_NOTE)
        open_note.setObjectName("GameButton")
        open_note.clicked.connect(self._open_session_note)
        completed_layout.addWidget(open_note, alignment=Qt.AlignmentFlag.AlignCenter)
        self._game_area.addWidget(completed)

        self._processing_file_card = QFrame(parent)
        self._processing_file_card.setObjectName("Card")
        file_layout = QVBoxLayout(self._processing_file_card)
        file_layout.setContentsMargins(*(metrics.CARD_PADDING,) * 4)
        file_layout.setSpacing(metrics.SPACING_SMALL)
        self._processing_file_name = QLabel(strings.GAME_FILE_LOADING)
        self._processing_file_name.setObjectName("CardTitle")
        self._processing_file_name.setWordWrap(True)
        self._processing_file_meta = QLabel()
        self._processing_file_meta.setObjectName("Muted")
        self._processing_file_meta.setWordWrap(True)
        file_layout.addWidget(self._processing_file_name)
        file_layout.addWidget(self._processing_file_meta)

        self._game_area.hide()
        self._processing_file_card.hide()

    def _game_panel_width(self) -> int:
        if self.window().width() >= 1280:
            return metrics.GAME_SIDE_WIDTH_WIDE
        return metrics.GAME_SIDE_WIDTH_NARROW

    def _sync_game_area(self) -> None:
        if not self._game_mode or self._game_completed:
            return
        grid_width = self._grid.contentsRect().width()
        if grid_width <= 0:
            return
        left_width = (grid_width - self._game_panel_width()
                      - self._grid.horizontalSpacing() - 2 * GAME_CARD_PADDING)
        self._game_area.setCurrentIndex(
            1 if left_width < metrics.GAME_FIELD_MIN_WIDTH else 0)

    def _set_game_mode(self, completed: bool | None) -> None:
        self._game_mode = completed is not None
        self._game_completed = completed is True
        if self._game_mode:
            self._game_area.setCurrentIndex(2 if self._game_completed else 0)
        self._relayout()

    def _set_processing_file(self, path: str | None) -> None:
        self._game_file_path = path
        if path:
            self._processing_file_name.setText(Path(path).name)
            self._processing_file_meta.setText(file_meta(path, strings.ADD_LANG_UK))
        else:
            self._processing_file_name.setText(strings.GAME_FILE_UNAVAILABLE)
            self._processing_file_meta.clear()

    def _load_processing_file(self, session_id: str) -> None:
        self._game_file_request += 1
        request = self._game_file_request
        self._processing_file_name.setText(strings.GAME_FILE_LOADING)

        def loaded(info: dict) -> None:
            if request != self._game_file_request or session_id != self._session_id:
                return
            self._set_processing_file(info["path"])

        self.call(self.facade.get_audio_info, session_id, on_success=loaded,
                  on_error=lambda exc: self._processing_file_failed(request, exc))

    def _load_game_setting(self) -> None:
        self._game_settings_request += 1
        request = self._game_settings_request
        self._game_settings_loaded = False
        self._game_settings_pending = True
        self.call(
            self.facade.get_settings,
            on_success=lambda settings: self._apply_game_setting(settings, request),
            on_error=lambda exc: self._game_setting_failed(exc, request),
        )

    def _apply_game_setting(self, settings: dict, request: int) -> None:
        if request != self._game_settings_request:
            return
        self._game_settings_pending = False
        self._game_settings_loaded = True
        self._show_game = bool(settings["show_game"])
        if self._pipeline_active:
            self._set_game_mode(False if self._show_game else None)

    def _game_setting_failed(self, exc: BaseException, request: int) -> None:
        if request != self._game_settings_request:
            return
        self._game_settings_pending = False
        self._game_settings_loaded = False
        show_error(self, exc)

    def _processing_file_failed(self, request: int, exc: BaseException) -> None:
        if request == self._game_file_request:
            self._set_processing_file(None)
            show_error(self, exc)

    def _set_side_visible(self, visible: bool) -> None:
        self._side_visible = visible
        self._stages.setVisible(visible)
        self._actions.setVisible(visible)
        self._relayout()

    def _set_form_hidden(self, hidden: bool) -> None:
        self._form_hidden = hidden
        self._drop.setVisible(not hidden)
        self._controls.setVisible(not hidden)
        self._relayout()

    def _set_form_enabled(self, enabled: bool) -> None:
        self._drop.setEnabled(enabled)
        self._controls.setEnabled(enabled)

    def resizeEvent(self, event) -> None:  # noqa: N802 (Qt API)
        super().resizeEvent(event)
        self._update_layout_mode()

    def _build_side(self) -> None:
        """Processing stages and the action area (hint + buttons, stacked at full width)."""
        self._stages = StageList()
        self._actions = QWidget()
        col = QVBoxLayout(self._actions)
        col.setContentsMargins(0, 0, 0, 0)
        col.setSpacing(metrics.SPACING)
        self._hint = QLabel(strings.ADD_UNFINISHED_HINT)
        self._hint.setObjectName("Muted")
        self._hint.setWordWrap(True)
        col.addWidget(self._hint)
        self._leave = secondary_button(strings.ADD_LEAVE)
        self._repeat = primary_button(strings.ADD_REPEAT)      # After a failure.
        self._continue = primary_button(strings.ADD_CONTINUE)  # After an interruption.
        self._to_profile = primary_button(strings.ADD_TO_PROFILE)
        self._leave.clicked.connect(self._open_profile)
        self._to_profile.clicked.connect(self._open_profile)
        self._repeat.clicked.connect(self._replace_form)
        self._continue.clicked.connect(self._start_pipeline)
        for btn in (self._repeat, self._continue, self._to_profile, self._leave):
            col.addWidget(btn)  # Primary action above the secondary "Go to profile" button.
        self._stages.hide()
        self._actions.hide()

    # ------------------------------------------------------------ form layout
    def _build_form(self) -> None:
        # File area: large and empty, or a compact details card after a file is added.
        self._drop = DropZone()
        self._drop.file_selected.connect(self._on_file_selected)
        self._drop.file_cleared.connect(self._on_file_cleared)
        self._drop.file_rejected.connect(lambda text: show_error(self, text))

        self._lang = Select()
        self._lang.addItem(strings.ADD_LANG_UK, "uk")
        self._lang.currentIndexChanged.connect(lambda _i: self._update_meta())
        self._date = DateField()

        # Language and date fields, with "Start processing" to the right in form mode.
        # The hint below explains why the button is disabled.
        self._controls = QWidget()
        grid = QGridLayout(self._controls)
        grid.setContentsMargins(0, 0, 0, 0)
        grid.setHorizontalSpacing(metrics.SPACING)
        grid.setVerticalSpacing(metrics.SPACING_SMALL)
        for column, (caption, widget) in enumerate(((strings.ADD_LANGUAGE, self._lang),
                                                    (strings.ADD_DATE, self._date))):
            label = QLabel(caption)
            label.setObjectName("Muted")
            grid.addWidget(label, 0, column)
            grid.addWidget(widget, 1, column)
        grid.setColumnStretch(2, 1)
        self._start = primary_button(strings.ADD_START)
        self._start.clicked.connect(self._on_start)
        grid.addWidget(self._start, 1, 3, alignment=Qt.AlignmentFlag.AlignRight)
        self._start_hint = QLabel(strings.ADD_START_HINT)
        self._start_hint.setObjectName("Muted")
        grid.addWidget(self._start_hint, 2, 2, 1, 2, alignment=Qt.AlignmentFlag.AlignRight)

    # ------------------------------------------------------------------ modes
    def on_open(self, **params: Any) -> None:
        self._load_game_setting()
        if self.is_processing():
            self._set_game_mode(None)
            self._show_progress_mode(resumed=True)
            if self._pipeline_active:
                if self._game_file_path is None and self._session_id is not None:
                    self._load_processing_file(self._session_id)
            self._refresh_state()
            return
        self._set_game_mode(None)
        self._generation += 1
        self._state_request += 1
        self._game_file_request += 1
        self._game_file_path = None
        generation = self._generation
        self._patient_id = params["patient_id"]
        self._session_id = None
        self._replacing = False
        self._show_progress_mode(resumed=True)
        self._crumb.set_path([strings.NAV_PATIENTS, strings.ADD_CRUMB])
        self._stages.reset()
        self._number.clear()

        def loaded(profile):
            if generation != self._generation:
                return
            self._patient_name = profile["name"] or strings.NO_NAME
            self._crumb.set_path([strings.NAV_PATIENTS, self._patient_name, strings.ADD_CRUMB])
            sessions = profile["sessions"]
            requested = params.get("session_id")
            session = next((s for s in sessions if s["session_id"] == requested), None) if requested else next(
                (s for s in sessions if not s["is_ready"]), None)
            if requested and session is None:
                show_error(self, strings.ADD_SESSION_MISSING)
                self._leave.show()
                return
            if session is not None:
                self._session_id = session["session_id"]
                self._number.setText(strings.ADD_NUMBER_FMT.format(number=session["number"]))
                self._refresh_state()
            else:
                number = 1 + max((s["number"] for s in sessions), default=0)
                self._number.setText(strings.ADD_NUMBER_FMT.format(number=number))
                self._show_form_mode()

        def failed(error):
            if generation == self._generation:
                show_error(self, error)
                self._leave.show()

        self.call(self.facade.get_patient_profile, self._patient_id, on_success=loaded, on_error=failed)

    def _replace_form(self):
        self._replacing = True
        self._show_form_mode()

    def _show_form_mode(self) -> None:
        self._set_game_mode(None)
        self._state_request += 1
        self._drop.clear()
        self._date.setDate(QDate.currentDate())
        self._stages.reset()
        self._hide_actions()
        self._start.show()
        self._form_hidden = False
        self._drop.show()
        self._controls.show()
        self._set_side_visible(False)
        self._set_form_enabled(True)
        self._update_start()

    def _show_progress_mode(self, resumed: bool = False) -> None:
        """New run: keep the form on the left (disabled) and stages on the right.
        Existing or interrupted session: hide the form and show stages only."""
        self._set_form_enabled(False)
        self._start.hide()
        self._start_hint.hide()
        self._hide_actions()
        self._form_hidden = resumed
        self._drop.setVisible(not resumed)
        self._controls.setVisible(not resumed)
        self._set_side_visible(True)

    def _hide_actions(self) -> None:
        for widget in (self._hint, self._leave, self._repeat, self._continue, self._to_profile):
            widget.hide()

    def _on_file_selected(self, path: str) -> None:
        channels = audio_meta.wav_channels(path)
        if channels is None:
            self._drop.clear()
            show_error(self, strings.ADD_WAV_FORMAT)
            return
        if channels != 2:
            # The real facade accepts only two-channel recordings (doctor/patient), so report it now.
            self._drop.clear()
            show_error(self, strings.ADD_NOT_STEREO)
            return
        self._update_meta()
        self._update_start()

    def _on_file_cleared(self) -> None:
        self._update_start()

    def _update_meta(self) -> None:
        if self._drop.path:
            self._drop.set_meta(file_meta(self._drop.path, self._lang.currentText()))

    def _update_start(self) -> None:
        has_file = self._drop.path is not None
        self._start.setEnabled(has_file)
        self._start_hint.setVisible(not has_file)

    def is_processing(self) -> bool:
        return self._registering or self._pipeline_active or (self._worker is not None and self._worker.isRunning())

    # ------------------------------------------------------------------ start
    def _on_start(self) -> None:
        path = self._drop.path
        if self.is_processing() or not path or self._patient_id is None:
            return
        self._set_form_enabled(False)
        if self._replacing and not confirm_destructive(self, strings.ADD_REPEAT,
                                                       strings.ADD_REPLACE_WARNING, strings.ADD_REPEAT):
            self._replacing = False
            self._show_progress_mode(resumed=True)
            self._refresh_state()
            return
        self._registering = True
        self._notify_activity()
        action = self.facade.replace_session if self._replacing else self.facade.add_session
        ids = (self._patient_id, self._session_id) if self._replacing else (self._patient_id,)
        self.call(action, *ids, path,
                  self._lang.currentData(), self._date.date().toString(_ISO_DATE),
                  on_success=self._on_session_added, on_error=self._on_add_failed)

    def _on_session_added(self, session_id: str) -> None:
        self._registering = False
        self._replacing = False
        self._session_id = session_id
        self._show_progress_mode()
        self._start_pipeline()

    def _on_add_failed(self, exc: BaseException) -> None:
        self._registering = False
        self._notify_activity()
        if self._form_hidden:
            self._show_form_mode()
        else:
            self._set_form_enabled(True)
        show_error(self, exc)

    def _start_pipeline(self) -> None:
        """Start or retry processing the current session in a background thread."""
        if self._session_id is None or self.is_processing():
            return
        self._pipeline_active = True
        self._hide_actions()
        if self._drop.path:
            self._set_processing_file(self._drop.path)
        elif self._game_file_path is None:
            self._load_processing_file(self._session_id)
        self._worker = PipelineWorker(self.facade, self._session_id, parent=self)
        self._worker.progress.connect(self._on_progress)
        self._worker.succeeded.connect(self._on_succeeded)
        self._worker.failed.connect(self._on_failed)
        self._worker.finished.connect(self._worker_finished)
        self._worker.start()
        if self._game_settings_loaded:
            self._set_game_mode(False if self._show_game else None)
        else:
            self._set_game_mode(None)
            if not self._game_settings_pending:
                self._load_game_setting()
        self._notify_activity()
        self._refresh_state()

    # ---------------------------------------------------- progress and completion
    def active_route(self):
        params = {"patient_id": self._patient_id}
        if self._session_id:
            params["session_id"] = self._session_id
        return params

    def _notify_activity(self):
        label = f"{self._patient_name} · {self._number.text()}" if self.is_processing() else None
        self.window().set_processing_notice(label)

    def _worker_finished(self):
        self._notify_activity()
        self._refresh_state()

    def _on_progress(self, _step: str, _state: str) -> None:
        self._refresh_state()  # Do not parse stage names; get the state from the facade.

    def _on_succeeded(self) -> None:
        self._pipeline_active = False
        self._set_game_mode(True)
        self._notify_activity()
        self._refresh_state()
        toast = getattr(self.window(), "toast", None)
        if toast is not None:
            toast.show_message(strings.ADD_DONE_TOAST)

    def _on_failed(self, exc: BaseException) -> None:
        self._pipeline_active = False
        self._set_game_mode(None)
        self._notify_activity()
        show_error(self, exc)
        self._refresh_state()  # The "error" state shows the "Retry processing" button.

    def _refresh_state(self) -> None:
        if self._session_id is None:
            return
        self._state_request += 1
        rid = self._state_request
        self.call(self.facade.get_processing_state, self._session_id,
                  on_success=lambda state: self._apply_state(state, rid),
                  on_error=lambda exc: show_error(self, exc) if rid == self._state_request else None)

    def _apply_state(self, state: dict, rid: int) -> None:
        if rid != self._state_request:
            return
        self._stages.set_states(state["stages"])
        self._stages.set_error(state["error"])
        self._apply_actions(state)
        QTimer.singleShot(0, self._sync_drop_height)

    def _apply_actions(self, state: dict) -> None:
        """The hint and buttons depend only on the processing state (see the module docstring)."""
        running = self.is_processing()
        self._stages.set_footer_visible(running)
        self._hide_actions()
        if running:
            return
        if state["finished"]:
            self._to_profile.show()
            return
        self._leave.show()
        if state["error"]:
            self._hint.setText(strings.ADD_FAILED_HINT)
            self._repeat.show()
            self._continue.show()
        else:
            self._hint.setText(strings.ADD_UNFINISHED_HINT)
            self._continue.show()
            self._repeat.show()
        self._hint.show()

    def _open_profile(self) -> None:
        self.router.go(Route.PATIENT_PROFILE, patient_id=self._patient_id)

    def _open_session_note(self) -> None:
        if self._patient_id is not None and self._session_id is not None:
            self.router.go(Route.SESSION, patient_id=self._patient_id, session_id=self._session_id)
