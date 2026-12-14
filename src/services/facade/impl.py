"""Real facade implementation on top of the Orchestrator.

``ClarityScribeFacadeImpl`` implements every method of ``ClarityScribeFacade``.
Responsibilities are split as follows:

* this module reads the database through repositories, calls the Orchestrator
  for every state change, and translates errors into ``FacadeError``;
* ``views.py`` builds complex responses (SOAP, medical card, sources) from
  plain dicts and never touches the database;
* ``registry.py`` holds pure formatters (dates, ``mm:ss``, badges, stage states).

This module imports the Orchestrator only for type checking, so importing it
does not load ML libraries. ``factory.create_facade`` builds the real instance.
"""
from __future__ import annotations

from functools import wraps
import logging
from datetime import datetime, date
from pathlib import Path
from typing import TYPE_CHECKING, Any, Callable, Literal, TypeVar

from src.database.connection import Database
from src.database.repos import (
    BiomarkersRepo, 
    MedicalCardsRepo,
    PatientsRepo,
    SessionsRepo,
    SoapNotesRepo,
    TranscriptRepo,
)
from src.schemas.contracts import DoctorCommand, Edit

from .facade import (
    ClarityScribeFacade, 
    CleanupPendingError,
    ProgressCallback,
    FacadeError,
)
from src.systems.clinical_engine.exceptions import LLMRequestError
from src.database.exceptions import RepositoryError
from src.services.orchestrator.errors import AudioCleanupPending, DoctorInputError, StepFailedError
from src.systems.longitudinal.exceptions import LongitudinalError
from src.services.orchestrator.state import patient_badge, session_badge
from . import auth_store, backup, settings_store
from .views import build_soap_view, build_card_view
from .registry import (
    mmss, 
    patients_subtitle, 
    fmt_date,
    sessions_label,
    trend_direction,
    dynamics_view,
)

if TYPE_CHECKING:
    from src.services.orchestrator import Orchestrator

logger = logging.getLogger(__name__)

_GENERIC_ERROR = "Сталася помилка. Спробуйте ще раз"

# Session languages the pipeline supports (S1 is Ukrainian-only).
_LANGUAGES = ("uk",)

_PROCESS_ERRORS = {
    "quota_exhausted": "Квоту провайдера вичерпано. Перевірте квоту в кабінеті провайдера або виберіть іншого в налаштуваннях.",
    "missing_api_key": "Додайте API-ключ провайдера у Налаштуваннях і продовжте обробку.",
    "key_rejected": "Провайдер відхилив ключ або доступ до моделі. Перевірте ключ у Налаштуваннях.",
    "rate_limit": "Досягнуто ліміту провайдера. Спробуйте пізніше.",
    "provider_busy": "Провайдер тимчасово недоступний. Продовжте обробку пізніше.",
    "provider_request": "Провайдер відхилив запит. Перевірте налаштування моделі.",
    "provider_timeout": "Провайдер не відповів вчасно. Спробуйте продовжити обробку.",
    "network_unavailable": "Не вдалося з’єднатися з провайдером. Перевірте інтернет і продовжте обробку.",
    "NoSpeechError": "У записі не розпізнано мовлення. Перевірте файл і виберіть потрібний запис.",
}


def _process_error_message(code: str | None) -> str:
    from datetime import datetime

    if code and code.startswith("rate_limit_until:"):
        try:
            retry_at = datetime.fromtimestamp(int(code.split(":", 1)[1]))
        except (ValueError, OverflowError, OSError):
            return _PROCESS_ERRORS["rate_limit"]
        if retry_at <= datetime.now():
            return "Час очікування минув. Можна продовжити обробку."
        return f"Досягнуто ліміту провайдера. Спробуйте після {retry_at:%d.%m.%Y %H:%M:%S}."
    return _PROCESS_ERRORS.get(code, _GENERIC_ERROR)


# Any callable; lets ``_guard`` return the same type it receives.
F = TypeVar("F", bound=Callable[..., Any])


def _build_doctor_command(
    target: Literal["card", "soap"],
    entity_id: str,
    action: Literal["edit", "approve"],
    edits: list[dict[str, Any]],
    review_started_at: datetime,
    *,
    contacts: dict[str, Any] | None = None,
    evidence: dict[str, list[Any]] | None = None,
) -> DoctorCommand:
    return DoctorCommand(
        target=target,
        id=entity_id,
        action=action,
        edits=[Edit(path=edit["path"], new_value=edit["new_value"]) for edit in edits],
        contacts={} if contacts is None else contacts,
        evidence={} if evidence is None else evidence,
        review_started_at=review_started_at,
        at=datetime.now(review_started_at.tzinfo),
    )


def _guard(method: F) -> F:
    """Translate backend errors raised by a facade method into ``FacadeError``.

    The UI handles only ``FacadeError``, so every public facade method is
    wrapped with this decorator. Translation rules:

    * ``FacadeError`` is re-raised unchanged;
    * ``DoctorInputError`` (including ``InvalidTransitionError``) becomes
      ``FacadeError`` with the doctor-facing message;
    * ``StepFailedError``, ``RepositoryError``, ``OSError``,
      ``LongitudinalError`` (S5 dynamics, which the Orchestrator does not wrap)
      and ``LLMRequestError`` (unexpected answer to the LLM connection check)
      are logged with a traceback and become ``FacadeError`` with a generic
      message;
    * any other exception is a bug and propagates unchanged.

    Args:
        method: The facade method to wrap.

    Returns:
        The wrapped method with the same name, docstring and signature.
    """

    @wraps(method)
    def wrapped(*args, **kwargs):
        """Call ``method`` and translate the expected backend errors."""
        try:
            return method(*args, **kwargs)
        except FacadeError:
            raise
        except AudioCleanupPending as exc:
            raise CleanupPendingError(str(exc)) from exc
        except DoctorInputError as exc:
            raise FacadeError(str(exc)) from exc
        except StepFailedError as exc:
            raise FacadeError(_process_error_message(exc.error_message)) from exc
        except (RepositoryError, OSError, LongitudinalError, LLMRequestError) as exc:
            logger.warning("Facade %s: %s", method.__name__, type(exc).__name__)
            raise FacadeError(_GENERIC_ERROR) from exc

    return wrapped  # type: ignore[return-value]


class ClarityScribeFacadeImpl(ClarityScribeFacade):
    """Facade backed by the Orchestrator and the SQLite database.

    See ``facade.py`` for the exact response shape of every method.
    Reads go to the repositories; every change goes through the Orchestrator.
    """

    def __init__(self, orchestrator: Orchestrator, db: Database) -> None:
        """Store the backend objects and create the repositories.

        Args:
            orchestrator: Performs every state change (create, process, edit,
                approve, delete).
            db: Used for read-only queries that prepare data for the screens.
        """
        self._o = orchestrator
        self._db = db

        # Repositories are stateless; one instance of each is enough.
        self._patients = PatientsRepo()
        self._sessions = SessionsRepo()
        self._transcript = TranscriptRepo()
        self._biomarkers = BiomarkersRepo()
        self._cards = MedicalCardsRepo()
        self._soap = SoapNotesRepo()

    # ------------------------------------------------------------------ patients

    @_guard
    def list_patients(self, query: str = "") -> list[dict[str, Any]]:
        """Patient rows for the main list, filtered by name (read-only)."""
        prefix = query.strip().casefold()
        with self._db.read() as conn:
            patients = self._patients.list_with_sessions(conn)

        rows = []
        for patient in patients:
            name = patient["preferred_name"] if patient["preferred_name"] is not None else "Без імені"
            if prefix and prefix not in name.casefold():
                continue
            rows.append({
                "patient_id": patient["patient_id"],
                "name": name,
                "subtitle": patients_subtitle(patient),
                "badge": patient_badge(patient["sessions"]),
            })
        return sorted(rows, key=lambda x: x["name"].casefold())

        
    @_guard
    def create_patient(self, contacts: dict[str, Any]) -> str:
        """Create a patient via the Orchestrator and return the new id."""
        return self._o.create_patient(contacts)

    @_guard
    def delete_patient(self, patient_id: str) -> None:
        """Delete a patient with all sessions via the Orchestrator."""
        return self._o.delete_patient(patient_id)

    @_guard
    def get_patient_profile(self, patient_id: str) -> dict[str, Any]:
        """Profile screen: contacts line and the session list (read-only)."""
        with self._db.read() as conn:
            patient = self._patients.get(conn, patient_id)
            sessions = self._sessions.list_by_patient(conn, patient_id)
            card = self._cards.find(conn, patient_id)
        parts = [patient["phone"], patient["email"]]
        if patient["preferred_channel"]:
            parts.append(f"зручний канал: {patient['preferred_channel']}")

        rows = []
        for s in sessions:
            rows.append({
                "session_id": s["session_id"],
                "number": s["session_number"],
                "date": fmt_date(date.fromisoformat(s["session_date"])),
                "subtitle": "SOAP-нотатка • медкартка" if s["session_number"] == 1 else "SOAP-нотатка",
                "badge": session_badge(s["status"], s["failed_step"]),
                "is_ready": s["status"] in ("drafted", "approved"),
            })

        return {
            "patient_id": patient_id,
            "name": patient["preferred_name"] or "Без імені",
            "contacts_line": " • ".join(p for p in parts if p),
            "has_card": card is not None and card["status"] != "generated",
            "has_dynamics": sum(s["status"] == "approved" for s in sessions) >= 2,
            "sessions": rows,
        }

    # ---------------------------------------------------------------- processing

    @_guard
    def next_session_number(self, patient_id: str) -> int:
        """Number the next session of this patient will get."""
        return self._o.next_session_number(patient_id)
    
    @_guard
    def add_session(self, patient_id: str, wav_path: str, language: str, session_date: str) -> str:
        """Register a new recording via the Orchestrator and return its id.

        The channel roles come from the ``channels_swapped`` setting at the
        moment of the call. The setting applies only to new sessions and to
        restarts of an unfinished session; existing sessions keep their map.
        """
        return self._o.register_session(
            patient_id, wav_path, language, session_date, self._channel_map()
        )

    @_guard
    def replace_session(self, patient_id, session_id, wav_path, language, session_date):
        return self._o.register_session(patient_id, wav_path, language, session_date,
                                        self._channel_map(), replace_session_id=session_id)

    def _channel_map(self) -> dict[str, int]:
        """Roles to WAV channels according to the ``channels_swapped`` setting."""
        if self.get_settings()["channels_swapped"]:
            return {"DOCTOR": 1, "PATIENT": 0}
        return {"DOCTOR": 0, "PATIENT": 1}

    @_guard
    def process_session(self, session_id: str, on_progress: ProgressCallback | None = None) -> None:
        """Run the pipeline steps until the session needs the doctor."""
        callback = None
        if on_progress is not None:
            callback = lambda step, state: on_progress(step.value, state)
        self._o.run_until_blocked(session_id, callback)

    @_guard
    def get_processing_state(self, session_id: str) -> dict[str, Any]:
        """Stage states for the progress screen."""
        state = self._o.get_processing_state(session_id)
        return {
            "stages": state["stages"],
            "error": _process_error_message(state["error"]) if state["failed_step"] else None,
            "finished": state["finished"],
        }

    @_guard
    def delete_session(self, session_id: str) -> None:
        """Delete one session via the Orchestrator."""
        return self._o.delete_session(session_id)

    # ---------------------------------------------------------------------- SOAP

    @_guard
    def get_soap(self, session_id: str) -> dict[str, Any]:
        """SOAP note of a session, shaped by ``views.py`` (read-only)."""
        with self._db.read() as conn:
            session = self._sessions.get(conn, session_id)
            patient = self._patients.get(conn, session["patient_id"])
            soap = self._soap.get(conn, session_id)
            
            if soap["status"] == "generated":
                raise FacadeError("Нотатка ще не готова.")
            
            segments = self._transcript.get_segments(conn, session_id)
            biomarkers = self._biomarkers.find(conn, session_id)
            session["biomarkers"] = biomarkers
            
            card = self._cards.find(conn, session["patient_id"])
            card_approved = card is not None and card["status"] == "approved"

            first_session = None
            if session["session_number"] != 1:
                first_session = self._sessions.get_by_number(conn, session["patient_id"], 1)
                first_session["biomarkers"] = self._biomarkers.find(conn, first_session["session_id"])
                
        return build_soap_view(soap, session, patient, first_session, segments, card_approved)

    @_guard
    def save_soap(self, session_id: str, edits: list[dict[str, Any]], review_started_at: datetime) -> None:
        """Save the doctor's SOAP edits without approving."""
        cmd = _build_doctor_command("soap", session_id, "edit", edits, review_started_at)
        self._o.apply_doctor_command(cmd)

    @_guard
    def approve_soap(self, session_id: str, edits: list[dict[str, Any]], review_started_at: datetime) -> None:
        """Save the doctor's SOAP edits and approve the note."""
        cmd = _build_doctor_command("soap", session_id, "approve", edits, review_started_at)
        self._o.apply_doctor_command(cmd)

    @_guard
    def get_transcript(self, session_id: str) -> list[dict[str, Any]]:
        """Transcript segments of a session (read-only)."""
        with self._db.read() as conn:
            segments = self._transcript.get_segments(conn, session_id)
            
        return [
            {
                "segment_id": s["segment_id"],
                "speaker": s["speaker"],
                "start": s["start_time"],
                "end": s["end_time"],
                "time": mmss(s["start_time"]),
                "text": s["text_raw"],
            }
            for s in segments
        ]

    def _resolve_audio_path(self, audio_path: str | None) -> str | None:
        if not audio_path:
            return None
        path = Path(audio_path)
        if not path.is_absolute():
            path = self._o.data_dir / path
        path = path.resolve()
        return str(path) if path.is_file() else None

    @_guard
    def get_audio_info(self, session_id: str) -> dict[str, Any]:
        """Audio file path and duration for the player (read-only)."""
        from src.services.orchestrator.audio_files import duration_seconds
        with self._db.read() as conn:
            session = self._sessions.get(conn, session_id)
        
        path = self._resolve_audio_path(session.get("audio_path"))
        if path is None:
            return {"path": None, "duration": 0.0}
            
        return {"path": path, "duration": duration_seconds(path)}

    @_guard
    def get_waveform(self, session_id: str) -> list[float]:
        """Waveform peaks for drawing the audio track (read-only)."""
        from src.services.orchestrator.audio_files import waveform_peaks
        with self._db.read() as conn:
            session = self._sessions.get(conn, session_id)
            
        path = self._resolve_audio_path(session.get("audio_path"))
        if path is None:
            return []
            
        return [float(p) for p in waveform_peaks(path, bins=900)]

    # -------------------------------------------------------------- medical card

    @_guard
    def get_card(self, patient_id: str) -> dict[str, Any]:
        """Medical card of a patient, shaped by ``views.py`` (read-only)."""
        with self._db.read() as conn:
            card = self._cards.find(conn, patient_id)
            if not card:
                raise FacadeError("Медкартка ще не готова.")
            if card["status"] == "generated":
                raise FacadeError("Медкартка ще не готова.")
                
            patient = self._patients.get(conn, patient_id)
            first_session = self._sessions.get_by_number(conn, patient_id, 1)
            segments = self._transcript.get_segments(conn, first_session["session_id"])
            first_soap = self._soap.find(conn, first_session["session_id"])
            first_soap_approved = first_soap is not None and first_soap["status"] == "approved"

        return build_card_view(card, patient, segments, first_session["session_date"],
                               first_soap_approved)

    @_guard
    def save_card(
        self,
        patient_id: str,
        edits: list[dict[str, Any]],
        review_started_at: datetime,
        *,
        contacts: dict[str, Any] | None = None,
        evidence: dict[str, list[Any]] | None = None,
    ) -> None:
        """Save the doctor's card edits without approving."""
        cmd = _build_doctor_command(
            "card", patient_id, "edit", edits, review_started_at,
            contacts=contacts, evidence=evidence,
        )
        self._o.apply_doctor_command(cmd)

    @_guard
    def approve_card(
        self,
        patient_id: str,
        edits: list[dict[str, Any]],
        review_started_at: datetime,
        *,
        contacts: dict[str, Any] | None = None,
        evidence: dict[str, list[Any]] | None = None,
    ) -> None:
        """Save the doctor's card edits and approve the card."""
        cmd = _build_doctor_command(
            "card", patient_id, "approve", edits, review_started_at,
            contacts=contacts, evidence=evidence,
        )
        self._o.apply_doctor_command(cmd)

    # ------------------------------------------------------------------ dynamics

    @_guard
    def get_dynamics(self, patient_id: str) -> dict[str, Any]:
        """Biomarker trends across approved sessions of a patient."""
        result = self._o.get_dynamics(patient_id)
        if result is None:
            with self._db.read() as conn:
                approved = [s["session_number"]
                            for s in self._sessions.list_by_patient(conn, patient_id)
                            if s["status"] == "approved"]
            return {"available": False, "sessions_label": sessions_label(approved),
                    "trends": [], "summary_text": ""}

        trends = []
        numbers: set[int] = set()
        for trend in result.trends:
            stats = trend.statistics
            numbers.update(p.session_number for p in trend.points)
            trends.append({
                "metric": trend.metric,
                "values": [{"session_number": p.session_number, "value": p.value}
                        for p in trend.points],
                "slope": stats.slope_per_session,
                "direction": trend_direction(stats.slope_per_session, stats.baseline_value),
            })
        return dynamics_view(trends, sorted(numbers))

    # ----------------------------------------------------------------- llm`s connection

    @_guard
    def test_llm_connection(self, provider: str, api_key: str) -> dict[str, Any]:
        """Check that the LLM provider accepts the key. Sends no patient data.

        Returns:
            ``{"ok": bool, "message": str, "latency_ms": int | None}``
        """
        from .connection_check import check_connection
        return check_connection(provider, api_key)

    # ----------------------------------------------------------------- settings

    @_guard
    def get_settings(self) -> dict[str, Any]:
        """Read the saved settings; see ``facade.py`` for the response shape.

        Preferences are read from the local settings store. ``has_api_key`` only
        reports whether a key is saved; the key itself is never returned.
        """
        data_dir = Path(self._o.data_dir)
        saved = settings_store.load(data_dir)
        provider = saved["llm_provider"]
        return {
            "channels_swapped": saved["channels_swapped"] is True,
            "language": saved["language"],
            "llm_provider": provider,
            "show_game": saved["show_game"] is True,
            "has_api_key": settings_store.has_api_key(data_dir, provider),
            "db_path": str(self._db.db_path),
            "audio_dir": str(data_dir / "audio"),
            "providers": list(settings_store.PROVIDER_ENV_KEYS),
            "saved_keys": {p: settings_store.has_api_key(data_dir, p) for p in settings_store.PROVIDER_ENV_KEYS},
            "languages": list(_LANGUAGES),
        }

    @_guard
    def save_settings(self, channels_swapped: bool,
                      language: str,
                      llm_provider: str,
                      api_key: str | None = None,
                      show_game: bool = True) -> None:
        """Validate and save the settings; see ``facade.py`` for the rules.

        All values are checked before anything is written, so invalid input
        changes nothing. A non-empty ``api_key`` replaces the saved key in
        the data directory's ``.env``; the key is never logged.
        """
        if api_key and any(ch in api_key for ch in ("\x00", "\r", "\n")):
            raise FacadeError("Некоректний API-ключ")
        if llm_provider not in settings_store.PROVIDER_ENV_KEYS:
            raise FacadeError("Непідтримуваний провайдер")
        if language not in _LANGUAGES:
            raise FacadeError("Непідтримувана мова")
        data_dir = Path(self._o.data_dir)
        settings_store.save(data_dir, {
            "channels_swapped": bool(channels_swapped),
            "language": language,
            "llm_provider": llm_provider,
            "show_game": bool(show_game),
        }, (api_key or "").strip() or None)

    # ------------------------------------------------------------------ password

    @_guard
    def get_auth_state(self) -> dict[str, Any]:
        """Report whether a password exists and whether login is cooling down."""
        data_dir = Path(self._o.data_dir)
        return {"password_set": auth_store.is_set(data_dir),
                "locked_seconds": auth_store.locked_seconds(data_dir)}

    @_guard
    def set_password(self, password: str) -> str:
        """Create the password on the first launch; returns the one-time recovery key."""
        try:
            return auth_store.create(Path(self._o.data_dir), password)
        except auth_store.AuthError as exc:
            raise FacadeError(str(exc)) from exc

    @_guard
    def verify_password(self, password: str) -> None:
        """Check the login password; wrong attempts are counted and delayed."""
        try:
            auth_store.verify(Path(self._o.data_dir), password)
        except auth_store.AuthError as exc:
            raise FacadeError(str(exc)) from exc

    @_guard
    def reset_password(self, recovery_key: str, new_password: str) -> str:
        """Replace the password using the recovery key; returns a new recovery key."""
        try:
            return auth_store.reset(Path(self._o.data_dir), recovery_key, new_password)
        except auth_store.AuthError as exc:
            raise FacadeError(str(exc)) from exc

    # -------------------------------------------------------------------- backup

    @_guard
    def export_data(self, dest_path: str) -> dict[str, Any]:
        """Write the database and audio to a ZIP; processing is blocked meanwhile."""
        with self._o.exclusive():
            try:
                return backup.export_backup(self._db.db_path, Path(self._o.data_dir), Path(dest_path))
            except backup.BackupError as exc:
                raise FacadeError(str(exc)) from exc

    @_guard
    def inspect_backup(self, src_path: str) -> dict[str, Any]:
        """Validate the archive and read its counts; the current data is not touched."""
        try:
            return backup.inspect_backup(Path(src_path))
        except backup.BackupError as exc:
            raise FacadeError(str(exc)) from exc

    @_guard
    def import_data(self, src_path: str) -> dict[str, Any]:
        """Replace the database and audio with the archive; see ``backup.import_backup``."""
        with self._o.exclusive():
            try:
                result = backup.import_backup(Path(src_path), Path(self._o.data_dir), self._db.db_path)
            except backup.BackupError as exc:
                raise FacadeError(str(exc)) from exc
            self._db.init_schema()  # adds tables missing from older archives
        self._o.retry_audio_cleanup()
        return result
