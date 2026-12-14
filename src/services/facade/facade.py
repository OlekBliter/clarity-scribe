"""Application facade: the single entry point of the UI.

This module defines the *contract* between the UI (``src/app``) and the backend:

* ``FacadeError`` - the only exception the UI ever sees;
* ``ClarityScribeFacade`` - the abstract interface with the exact shape of every response.

The real implementation (on top of the Orchestrator) and ``ClarityScribeFacadeStub``
(``stub.py``) both subclass ``ClarityScribeFacade``, so they are interchangeable.

Rules:

* every method returns plain ``dict`` / ``list`` / ``str`` / ``int`` / ``bool`` / ``None``;
* nothing here depends on Qt;
* all UI texts live in the UI (``ui/strings.py``); the facade returns *kinds*
  (``"review"``, ``"done"``, ...) instead of captions, except for ready-made
  display lines such as ``"5 сесій • остання 02.10.2026"``;
* times shown to the user are strings ``"mm:ss"``, dates are ``"dd.mm.yyyy"``.
"""
from __future__ import annotations

from abc import ABC, abstractmethod
from datetime import datetime
from typing import Any, Callable

# on_progress(step, state): step is one of PROCESSING_STEPS, state is "running" or "done".
ProgressCallback = Callable[[str, str], None]

# Orchestrator steps in execution order (S3 steps run for session #1 only).
PROCESSING_STEPS = (
    "s1",
    "s6_sanitize",
    "s2",
    "s3_generate",
    "s3_restore",
    "s4_generate",
    "s4_restore",
    "mark_drafted",
)

# The five rows of the "Record processing" panel, in display order.
STAGE_KEYS = ("transcription", "anonymization", "biomarkers", "medical_card", "soap")

# State of one stage row.
STAGE_STATES = ("done", "running", "pending", "not_needed", "error")

# Badge kinds (None = no badge).
BADGE_KINDS = ("review", "approved", "processing", "error")

# Field state kinds of the medical card.
FIELD_STATES = ("normal", "from_conversation", "attention", "contradictory")

# Trend direction kinds.
DIRECTIONS = ("up", "down", "stable")


class FacadeError(Exception):
    """The only exception the UI has to handle.

    Attributes:
        user_message: A ready-to-show Ukrainian message for the error banner.
    """

    def __init__(self, user_message: str) -> None:
        super().__init__(user_message)
        self.user_message = user_message


class CleanupPendingError(FacadeError):
    """The record is deleted, but audio removal is still pending."""


class ClarityScribeFacade(ABC):
    """Abstract facade. See the docstring of each method for the response shape."""

    # ------------------------------------------------------------------ patients

    @abstractmethod
    def list_patients(self, query: str = "") -> list[dict[str, Any]]:
        """Return patient rows filtered by a case-insensitive name substring.

        Returns:
            ``[{"patient_id": str, "name": str,
                "subtitle": "5 сесій • остання 02.10.2026" | "Немає сесій",
                "badge": "review" | "approved" | "processing" | "error" | None}]``
            Badge priority: error -> processing -> review -> approved.
        """

    @abstractmethod
    def create_patient(self, contacts: dict[str, Any]) -> str:
        """Create a patient and return ``patient_id``.

        Args:
            contacts: Any subset of ``preferred_name, birth_date, phone, email,
                preferred_channel, emergency_name, emergency_relation, emergency_phone,
                emergency_consent``. All fields are optional.
        """

    @abstractmethod
    def delete_patient(self, patient_id: str) -> None:
        """Delete the patient with all sessions and audio files."""

    @abstractmethod
    def get_patient_profile(self, patient_id: str) -> dict[str, Any]:
        """Return the data of the patient profile screen.

        Returns:
            ``{"patient_id": str, "name": str,
               "contacts_line": "+380... • mail • зручний канал: Telegram",
               "has_card": bool,          # the "Medical card" button is active
               "has_dynamics": bool,      # >= 2 approved sessions
               "sessions": [              # newest first
                   {"session_id": str, "number": int, "date": "02.10.2026",
                    "subtitle": "SOAP-нотатка" | "SOAP-нотатка • медкартка",
                    "badge": "review" | "approved" | "processing" | "error" | None,
                    "is_ready": bool}]}``  # True -> open SOAP, False -> open progress screen
        """

    # ------------------------------------------------------------ session upload

    @abstractmethod
    def next_session_number(self, patient_id: str) -> int:
        """Return the number to show in the read-only "Номер сесії" field.

        It is the number of the last session if that session has not reached
        ``drafted`` yet (it must be completed or removed first), otherwise ``max + 1``; 1 for a new patient.
        """

    @abstractmethod
    def add_session(
        self, patient_id: str, wav_path: str, language: str, session_date: str
    ) -> str:
        """Register a session (step 0 only) and return ``session_id``.

        Args:
            patient_id: Owner of the session.
            wav_path: Path to a two-channel ``.wav`` file.
            language: Language code, currently only ``"uk"``.
            session_date: ``"YYYY-MM-DD"``.

        Raises:
            FacadeError: Not a two-channel ``.wav``, unreadable file, unknown patient.
        """

    @abstractmethod
    def replace_session(self, patient_id: str, session_id: str, wav_path: str, language: str,
                        session_date: str) -> str:
        """Replace the explicitly selected unfinished recording after confirmation."""

    @abstractmethod
    def process_session(
        self, session_id: str, on_progress: ProgressCallback | None = None
    ) -> None:
        """Run the pipeline synchronously until the session is ``drafted``.

        Raises:
            FacadeError: A step failed ("Сталася помилка. Спробуйте ще раз").
        """

    @abstractmethod
    def get_processing_state(self, session_id: str) -> dict[str, Any]:
        """Return the state of the "Обробка запису" panel.

        Returns:
            ``{"stages": [{"key": one of STAGE_KEYS,
                           "state": "done" | "running" | "pending" | "not_needed" | "error"}],
               "error": str | None,   # user message when a stage failed
               "finished": bool}``    # True when the session is drafted or approved
        """

    # --------------------------------------------------------------------- SOAP

    @abstractmethod
    def get_soap(self, session_id: str) -> dict[str, Any]:
        """Return the SOAP screen data.

        Returns:
            ``{"session_id": str, "patient_id": str, "patient_name": str,
               "number": int, "date": "02.10.2026",
               "status": "draft" | "approved", "badge": "review" | "approved",
               "editable": bool,
               "awaits_card": bool,
               "subjective": {"text": str,
                              "sources": [{"segment_id": int, "time": "07:45", "quote": str}]},
               "objective": {"text": str,
                             "chips": [{"metric": str, "value": float, "baseline": float | None,
                                        "arrow": "up" | "down" | None}]},
               "assessment": {"text": str, "basis": "doctor_stated" | "model_synthesis"},
               "plan": [{"text": str,
                        "origin": "doctor_stated" | "recommended" | "doctor_added"}]}``
            ``awaits_card`` is true for session #1 while the medical card is not approved:
            the session becomes approved only after both the note and the card are.
        """

    @abstractmethod
    def save_soap(
        self, session_id: str, edits: list[dict[str, Any]], review_started_at: datetime
    ) -> None:
        """Save doctor edits (status stays ``draft``).

        Args:
            edits: ``[{"path": "subjective.text" | "subjective.source_segments"
                       | "objective.text" | "assessment.text" | "plan[<i>].text"
                       | "plan[new]" | "plan[<i>].remove",
                       "new_value": ...}]``. ``subjective.source_segments`` accepts
                       a list of currently attached segment IDs; ``[]`` removes all sources.
                       ``plan[new]`` (``new_value`` = text) appends a plan item of the doctor's own
                       (origin ``doctor_added``); ``plan[<i>].remove`` deletes item ``i``, allowed only
                       for items with that origin. Send text edits first, then removals (highest
                       index first), then additions.
            review_started_at: When the doctor opened the screen.

        Raises:
            FacadeError: The note is already approved or a path is unknown.
        """

    @abstractmethod
    def approve_soap(
        self, session_id: str, edits: list[dict[str, Any]], review_started_at: datetime
    ) -> None:
        """Apply edits (if any) and approve the note. Same arguments as ``save_soap``."""

    @abstractmethod
    def get_transcript(self, session_id: str) -> list[dict[str, Any]]:
        """Return transcript lines (raw text: the screen is local).

        Returns:
            ``[{"segment_id": int, "speaker": "DOCTOR" | "PATIENT",
                "start": float, "end": float, "time": "07:45", "text": str}]``
        """

    @abstractmethod
    def get_audio_info(self, session_id: str) -> dict[str, Any]:
        """Return ``{"path": str | None, "duration": float}`` (seconds)."""

    @abstractmethod
    def get_waveform(self, session_id: str) -> list[float]:
        """Return waveform peaks in ``0..1`` (about 900 bins; ``[]`` if unavailable)."""

    @abstractmethod
    def delete_session(self, session_id: str) -> None:
        """Delete a session.

        Raises:
            FacadeError: Session #1 cannot be deleted while other sessions exist.
        """

    # ------------------------------------------------------------- medical card

    @abstractmethod
    def get_card(self, patient_id: str) -> dict[str, Any]:
        """Return the medical card screen data.

        Returns:
            ``{"patient_id": str, "patient_name": str, "date": "04.09.2026",
               "status": "draft" | "approved", "badge": "review" | "approved",
               "editable": bool,
               "awaits_soap": bool,
               "contacts": {"preferred_name": str | None, "birth_date": str | None,
                            "age": int | None, "phone": str | None, "email": str | None,
                            "preferred_channel": str | None,
                            "emergency_name": str | None, "emergency_relation": str | None,
                            "emergency_phone": str | None, "emergency_consent": bool | None},
               "fields": [{"field_id": str,
                           "state": "normal" | "from_conversation" | "attention" | "contradictory",
                           "value": str | bool | None,
                           "contradiction_text": str | None,
                           "sources": [{"segment_id": int, "time": "14:02", "quote": str}],
                           "edited_by_doctor": bool}]}``
            ``fields`` holds the 22 model fields plus the doctor fields
            (``scales.*``, ``hypotheses.*``, ``agreements.*``).
            ``awaits_soap`` is true while the SOAP note of session #1 is not approved:
            the session becomes approved only after both the card and the note are.

        Raises:
            FacadeError: The patient has no card yet.
        """

    @abstractmethod
    def save_card(
        self,
        patient_id: str,
        edits: list[dict[str, Any]],
        review_started_at: datetime,
        *,
        contacts: dict[str, Any] | None = None,
        evidence: dict[str, list[int]] | None = None,
    ) -> None:
        """Save card field, contact, and source edits without approving.

        ``contacts`` contains changed patient contact fields. ``evidence`` maps
        card field IDs to the currently attached segment IDs to keep; ``[]``
        removes all source links for that field.
        """

    @abstractmethod
    def approve_card(
        self,
        patient_id: str,
        edits: list[dict[str, Any]],
        review_started_at: datetime,
        *,
        contacts: dict[str, Any] | None = None,
        evidence: dict[str, list[int]] | None = None,
    ) -> None:
        """Apply card field, contact, and source edits and approve the card.

        ``contacts`` and ``evidence`` use the same format as ``save_card``.
        """

    # ----------------------------------------------------------------- dynamics

    @abstractmethod
    def get_dynamics(self, patient_id: str) -> dict[str, Any]:
        """Return the dynamics screen data.

        Returns:
            ``{"available": bool,           # False when < 2 approved sessions
               "sessions_label": "1–5",
               "trends": [{"metric": str,
                           "values": [{"session_number": int, "value": float}],
                           "slope": float | None,       # per session
                           "direction": "up" | "down" | "stable"}],
               "summary_text": str}``
        """

    # ----------------------------------------------------------------- llm`s connection

    @abstractmethod
    def test_llm_connection(self, provider: str, api_key: str) -> dict[str, Any]:
        """Check that the LLM provider accepts the key. Sends no patient data.

        Synchronous, timeout about 10 s (the UI calls it from a background
        thread). Saves nothing; the key is never logged or returned.

        Args:
            provider: Provider id: ``"gemini"`` (case-insensitive).
            api_key: Key from the settings form. If empty, the saved key is
                checked; without a saved key the result is ``ok=False``.

        Returns:
            ``{"ok": True, "message": "З'єднання встановлено", "latency_ms": 420}``
            ``{"ok": False, "message": "Неправильний API-ключ", "latency_ms": None}``
            Expected failures (wrong key, no internet, rate limit, timeout) are
            ``ok=False`` with a Ukrainian message, not exceptions.

        Raises:
            FacadeError: Unexpected failure ("Сталася помилка. Спробуйте ще раз").
        """

    # ----------------------------------------------------------------- settings

    @abstractmethod
    def get_settings(self) -> dict[str, Any]:
        """Return the current application settings for the Settings screen.

        The API key itself is never returned, only whether one is saved.
        ``db_path`` and ``audio_dir`` are read-only (shown, not edited).

        Returns:
            ``{"channels_swapped": bool,     # False: channel 0 = doctor, 1 = patient
               "language": "uk",
               "llm_provider": "gemini",
               "show_game": bool,
               "has_api_key": bool,
               "db_path": str,
               "audio_dir": str,
               "providers": ["gemini"],      # allowed llm_provider values
               "languages": ["uk"]}``        # allowed language values

            Example::

                {"channels_swapped": False, "language": "uk",
                 "llm_provider": "gemini", "has_api_key": True,
                 "show_game": True,
                 "db_path": "C:/Users/.../clarityscribe/clarityscribe.db",
                 "audio_dir": "C:/Users/.../clarityscribe/audio",
                 "providers": ["gemini"], "languages": ["uk"]}
        """

    @abstractmethod
    def save_settings(self, channels_swapped: bool,
                      language: str,
                      llm_provider: str,
                      api_key: str | None = None,
                      show_game: bool = True) -> None:
        """Save the settings from the Settings screen.

        Nothing is saved if any value is invalid. The key is never logged.

        Args:
            channels_swapped: ``True`` if channel 0 is the patient and
                channel 1 the doctor.
            language: Session language, one of ``get_settings()["languages"]``.
            llm_provider: Provider id, one of ``get_settings()["providers"]``.
            api_key: New API key. ``None`` or an empty string keeps the
                saved key unchanged.
            show_game: Whether to show the cat game while processing a recording.

        Raises:
            FacadeError: "Непідтримуваний провайдер", "Непідтримувана мова",
                or "Сталася помилка. Спробуйте ще раз" if saving fails.
        """

    # ----------------------------------------------------------------- password

    @abstractmethod
    def get_auth_state(self) -> dict[str, Any]:
        """Tell the UI which login screen to show.

        Returns:
            ``{"password_set": bool,      # False on the very first launch
               "locked_seconds": int}``   # >0 while too many wrong attempts are cooling down
        """

    @abstractmethod
    def set_password(self, password: str) -> str:
        """Create the doctor password on the first launch.

        The password must have 8..128 characters and not be only spaces.

        Returns:
            The recovery key ``"XXXX-XXXX-XXXX-XXXX-XXXX"``. It is shown once;
            only its hash is stored.
        Raises:
            FacadeError: "Пароль уже встановлено" or a validation message.
        """

    @abstractmethod
    def verify_password(self, password: str) -> None:
        """Check the password at login. Returns normally if it is right.

        Raises:
            FacadeError: "Неправильний пароль"; after 5 wrong attempts in a row
                "Забагато спроб. Спробуйте через N с" (the delay grows, up to 15 minutes).
        """

    @abstractmethod
    def reset_password(self, recovery_key: str, new_password: str) -> str:
        """Set a new password with the recovery key.

        Returns:
            A NEW recovery key (the old one stops working); shown once.
        Raises:
            FacadeError: "Неправильний ключ відновлення", a validation message, or the
                same cool-down message as ``verify_password``.
        """

    # ------------------------------------------------------------------- backup

    @abstractmethod
    def export_data(self, dest_path: str) -> dict[str, Any]:
        """Save the database and audio to a ZIP archive at ``dest_path``.

        Returns:
            ``{"patients": int, "sessions": int, "missing_audio": int, "size_bytes": int}``
            ``missing_audio`` counts sessions whose WAV file was not found.
        Raises:
            FacadeError: "Дочекайтеся завершення обробки запису",
                "Недоступно в демо-режимі", or the generic error if writing fails.
        """

    @abstractmethod
    def inspect_backup(self, src_path: str) -> dict[str, Any]:
        """Check that ``src_path`` is a ClarityScribe backup; changes nothing.

        Called before the import confirmation, so a wrong file is reported
        before the doctor is asked to replace the data.

        Returns:
            ``{"patients": int, "sessions": int, "created_at": str | None, "size_bytes": int}``
            ``created_at`` is the ISO time from the archive manifest, if present.
        Raises:
            FacadeError: "Файл не є резервною копією ClarityScribe",
                "Непідтримувана версія резервної копії",
                "База даних у резервній копії пошкоджена", "Недоступно в демо-режимі".
        """

    @abstractmethod
    def import_data(self, src_path: str) -> dict[str, Any]:
        """Replace the current data with the archive; old data goes to ``.pre-import-*``.

        Returns:
            ``{"patients": int, "sessions": int, "backup_dir": str}``
        Raises:
            FacadeError: "Дочекайтеся завершення обробки запису",
                "Файл не є резервною копією ClarityScribe", "Недоступно в демо-режимі".
        """
