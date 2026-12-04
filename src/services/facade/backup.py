"""Export and import of all local data (database + audio) as one ZIP archive.

Archive layout::

    manifest.json        format name, version, schema version, counts
    clarityscribe.db     consistent SQLite snapshot (journal_mode=DELETE)
    audio/<patient>/<session>/audio.wav

The API key (``.env``) and ``application.lock`` are never exported.
This module has no Qt and no Orchestrator dependency; the facade is responsible
for blocking processing while these functions run.
"""
from __future__ import annotations

import json
import os
import shutil
import sqlite3
import tempfile
import zipfile
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path, PurePosixPath
from typing import Any, Iterator

FORMAT_NAME = "clarityscribe-backup"
FORMAT_VERSION = 1
# Highest ``PRAGMA user_version`` this build understands.
SUPPORTED_SCHEMA_VERSION = 1

_MANIFEST = "manifest.json"
_DB_ARCNAME = "clarityscribe.db"
_AUDIO_PREFIX = "audio/"
_REQUIRED_TABLES = frozenset(
    {"patients", "sessions", "transcript_segments", "biomarkers", "medical_cards", "soap_notes"}
)
_STAGING_DIR = ".import-staging"


class BackupError(Exception):
    """Expected failure; the message is shown to the doctor as is."""


# ------------------------------------------------------------------ export

def export_backup(db_path: Path, data_dir: Path, dest_zip: Path) -> dict[str, Any]:
    """Write the database snapshot and the referenced audio files to ``dest_zip``.

    Audio is taken from ``sessions.audio_path``; absolute paths are copied into
    ``audio/<patient>/<session>/audio.wav`` and rewritten in the snapshot so the
    archive is portable. Sessions whose audio file is missing are still exported.

    Returns:
        ``{"patients": int, "sessions": int, "missing_audio": int, "size_bytes": int}``
    """
    db_path, data_dir, dest_zip = Path(db_path), Path(data_dir), Path(dest_zip)
    if not db_path.is_file():
        raise BackupError("Базу даних не знайдено")

    tmp_zip = dest_zip.with_name(dest_zip.name + ".tmp")
    with tempfile.TemporaryDirectory(prefix="clarityscribe-export-") as tmp:
        snapshot = Path(tmp) / _DB_ARCNAME
        _snapshot_database(db_path, snapshot)
        audio_files, missing, patients, sessions = _collect_audio(snapshot, data_dir)
        manifest = {
            "format": FORMAT_NAME,
            "version": FORMAT_VERSION,
            "schema_version": _user_version(snapshot),
            "created_at": datetime.now().astimezone().isoformat(timespec="seconds"),
            "patients": patients,
            "sessions": sessions,
        }
        try:
            with zipfile.ZipFile(tmp_zip, "w") as archive:
                archive.writestr(_MANIFEST, json.dumps(manifest, ensure_ascii=False, indent=2))
                archive.write(snapshot, _DB_ARCNAME, compress_type=zipfile.ZIP_DEFLATED)
                for arcname, source in audio_files:
                    # WAV barely compresses; storing it is much faster.
                    archive.write(source, arcname, compress_type=zipfile.ZIP_STORED)
            os.replace(tmp_zip, dest_zip)
        finally:
            tmp_zip.unlink(missing_ok=True)

    return {
        "patients": patients,
        "sessions": sessions,
        "missing_audio": missing,
        "size_bytes": dest_zip.stat().st_size,
    }


def _snapshot_database(db_path: Path, target: Path) -> None:
    """Consistent copy via the SQLite backup API (safe with WAL and open readers)."""
    source = sqlite3.connect(db_path, timeout=10.0)
    dest = sqlite3.connect(target)
    try:
        source.backup(dest)
        dest.execute("PRAGMA journal_mode = DELETE")  # single file, no -wal needed
        # Deleted sessions waiting for file cleanup make no sense in another data dir.
        if _has_table(dest, "pending_audio_cleanup"):
            dest.execute("DELETE FROM pending_audio_cleanup")
        dest.commit()
    finally:
        dest.close()
        source.close()


def _collect_audio(snapshot: Path, data_dir: Path) -> tuple[list[tuple[str, Path]], int, int, int]:
    """Return ``(arcname, source)`` pairs and rewrite absolute paths in the snapshot."""
    conn = sqlite3.connect(snapshot)
    try:
        patients = conn.execute("SELECT COUNT(*) FROM patients").fetchone()[0]
        rows = conn.execute("SELECT session_id, patient_id, audio_path FROM sessions").fetchall()
        files: list[tuple[str, Path]] = []
        missing = 0
        for session_id, patient_id, audio_path in rows:
            if not audio_path:
                missing += 1
                continue
            stored = Path(audio_path)
            if stored.is_absolute():
                source = stored
                arcname = f"audio/{patient_id}/{session_id}/audio.wav"
                conn.execute("UPDATE sessions SET audio_path = ? WHERE session_id = ?",
                             (arcname, session_id))
            else:
                source = data_dir / stored
                arcname = stored.as_posix()
            if not _is_safe_member(arcname) or not arcname.startswith(_AUDIO_PREFIX):
                raise BackupError("Некоректний шлях до аудіо в базі даних")
            if source.is_file():
                files.append((arcname, source))
            else:
                missing += 1
        conn.commit()
        return files, missing, patients, len(rows)
    finally:
        conn.close()


# ------------------------------------------------------------------ import

def inspect_backup(src_zip: Path) -> dict[str, Any]:
    """Check that ``src_zip`` is a valid backup without touching the current data.

    Validates the archive structure, the manifest, every path and the database
    (extracted alone to a temporary directory). Audio is not extracted, so this
    is fast enough to run before asking the doctor to confirm the import.

    Returns:
        ``{"patients": int, "sessions": int, "created_at": str | None, "size_bytes": int}``
    """
    src_zip = Path(src_zip)
    with _open_backup(src_zip) as (archive, manifest, _members):
        with tempfile.TemporaryDirectory(prefix="clarityscribe-inspect-") as tmp:
            try:
                archive.extract(_DB_ARCNAME, tmp)
            except (zipfile.BadZipFile, zipfile.LargeZipFile, OSError) as exc:
                raise BackupError("Файл не є резервною копією ClarityScribe") from exc
            patients, sessions = _validate_database(Path(tmp) / _DB_ARCNAME)
    created_at = manifest.get("created_at")
    return {
        "patients": patients,
        "sessions": sessions,
        "created_at": created_at if isinstance(created_at, str) else None,
        "size_bytes": src_zip.stat().st_size,
    }


def import_backup(src_zip: Path, data_dir: Path, db_path: Path) -> dict[str, Any]:
    """Replace the current database and audio with the archive contents.

    The archive is fully validated in a staging directory first. The current
    data is moved to ``data_dir/.pre-import-<timestamp>/``; on any failure
    during the swap everything is moved back.

    Returns:
        ``{"patients": int, "sessions": int, "backup_dir": str}``
    """
    src_zip, data_dir, db_path = Path(src_zip), Path(data_dir), Path(db_path)
    staging = data_dir / _STAGING_DIR
    shutil.rmtree(staging, ignore_errors=True)
    try:
        _extract_validated(src_zip, staging)
        patients, sessions = _validate_database(staging / _DB_ARCNAME)
        backup_dir = _swap_in(staging, data_dir, db_path)
    finally:
        shutil.rmtree(staging, ignore_errors=True)
    return {"patients": patients, "sessions": sessions, "backup_dir": str(backup_dir)}


@contextmanager
def _open_backup(src_zip: Path) -> Iterator[tuple[zipfile.ZipFile, dict, list[zipfile.ZipInfo]]]:
    """Open the archive and check its structure, manifest and member paths.

    Yields ``(archive, manifest, members)``; ``members`` excludes directories.
    """
    not_backup = BackupError("Файл не є резервною копією ClarityScribe")
    if not zipfile.is_zipfile(src_zip):
        raise not_backup
    try:
        archive = zipfile.ZipFile(src_zip)
    except (zipfile.BadZipFile, zipfile.LargeZipFile, OSError) as exc:
        raise not_backup from exc
    with archive:
        names = archive.namelist()
        if _MANIFEST not in names or _DB_ARCNAME not in names:
            raise not_backup
        try:
            manifest = json.loads(archive.read(_MANIFEST).decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError, zipfile.BadZipFile) as exc:
            raise not_backup from exc
        if not isinstance(manifest, dict) or manifest.get("format") != FORMAT_NAME:
            raise not_backup
        if manifest.get("version") != FORMAT_VERSION:
            raise BackupError("Непідтримувана версія резервної копії")

        members = []
        for info in archive.infolist():
            if info.is_dir():
                continue
            name = info.filename
            if name not in (_MANIFEST, _DB_ARCNAME) and not name.startswith(_AUDIO_PREFIX):
                raise not_backup
            if not _is_safe_member(name):
                raise BackupError("Архів містить небезпечні шляхи")
            members.append(info)
        yield archive, manifest, members


def _extract_validated(src_zip: Path, staging: Path) -> None:
    with _open_backup(src_zip) as (archive, _manifest, members):
        staging.mkdir(parents=True)
        needed = sum(info.file_size for info in members)
        if shutil.disk_usage(staging).free < needed * 1.1:
            raise BackupError("Недостатньо місця на диску для імпорту")
        try:
            for info in members:
                archive.extract(info, staging)
        except (zipfile.BadZipFile, zipfile.LargeZipFile) as exc:
            raise BackupError("Файл не є резервною копією ClarityScribe") from exc


def _validate_database(staged_db: Path) -> tuple[int, int]:
    try:
        conn = sqlite3.connect(f"file:{staged_db.as_posix()}?mode=ro", uri=True)
        try:
            if conn.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
                raise BackupError("База даних у резервній копії пошкоджена")
            tables = {row[0] for row in conn.execute(
                "SELECT name FROM sqlite_master WHERE type = 'table'")}
            if not _REQUIRED_TABLES <= tables:
                raise BackupError("Файл не є резервною копією ClarityScribe")
            if conn.execute("PRAGMA user_version").fetchone()[0] > SUPPORTED_SCHEMA_VERSION:
                raise BackupError("Резервну копію створено новішою версією застосунку")
            for (audio_path,) in conn.execute("SELECT audio_path FROM sessions"):
                if audio_path and (Path(audio_path).is_absolute() or not _is_safe_member(audio_path)):
                    raise BackupError("Резервна копія містить некоректні шляхи до аудіо")
            patients = conn.execute("SELECT COUNT(*) FROM patients").fetchone()[0]
            sessions = conn.execute("SELECT COUNT(*) FROM sessions").fetchone()[0]
            return patients, sessions
        finally:
            conn.close()
    except sqlite3.DatabaseError as exc:
        raise BackupError("База даних у резервній копії пошкоджена") from exc


def _swap_in(staging: Path, data_dir: Path, db_path: Path) -> Path:
    """Move current data aside and the staged data in; roll back on failure."""
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    backup_dir = data_dir / f".pre-import-{stamp}"
    suffix = 1
    while backup_dir.exists():
        suffix += 1
        backup_dir = data_dir / f".pre-import-{stamp}-{suffix}"
    backup_dir.mkdir()

    current = [db_path,
               db_path.with_name(db_path.name + "-wal"),
               db_path.with_name(db_path.name + "-shm"),
               data_dir / "audio"]
    moved: list[Path] = []
    installed: list[Path] = []
    try:
        for path in current:
            if path.exists():
                os.replace(path, backup_dir / path.name)
                moved.append(path)
        os.replace(staging / _DB_ARCNAME, db_path)
        installed.append(db_path)
        audio_target = data_dir / "audio"
        if (staging / "audio").is_dir():
            os.replace(staging / "audio", audio_target)
        else:
            audio_target.mkdir()
        installed.append(audio_target)
    except OSError as exc:
        for path in installed:
            if path.is_dir():
                shutil.rmtree(path, ignore_errors=True)
            else:
                path.unlink(missing_ok=True)
        for path in moved:
            os.replace(backup_dir / path.name, path)
        shutil.rmtree(backup_dir, ignore_errors=True)
        raise BackupError("Не вдалося замінити дані. Закрийте відкриті файли й спробуйте ще раз") from exc
    return backup_dir


# ------------------------------------------------------------------ helpers

def _is_safe_member(name: str) -> bool:
    """Relative POSIX path without ``..``, drive letters or backslashes."""
    if not name or "\\" in name or ":" in name or name.startswith("/"):
        return False
    return ".." not in PurePosixPath(name).parts


def _has_table(conn: sqlite3.Connection, name: str) -> bool:
    return conn.execute("SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = ?",
                        (name,)).fetchone() is not None


def _user_version(db: Path) -> int:
    conn = sqlite3.connect(db)
    try:
        return conn.execute("PRAGMA user_version").fetchone()[0]
    finally:
        conn.close()
