"""Local doctor password and recovery key (standard library only).

The password and the recovery key are never stored: only salted scrypt hashes
are kept in ``auth.json`` inside the data directory. The file is not part of
the database, so ``export_data`` / ``import_data`` neither copy nor overwrite it.

File format (``version`` 1)::

    {"version": 1,
     "password":  {"salt": hex, "hash": hex},
     "recovery":  {"salt": hex, "hash": hex},
     "scrypt":    {"n": 32768, "r": 8, "p": 1},
     "failed": int,           # consecutive wrong attempts
     "locked_until": float}   # unix time; 0 when not locked

Wrong attempts are counted in the file, so restarting the application does not
reset the delay. This is a barrier for the application window only: it does not
encrypt the database or the audio (see the project notes).
"""
from __future__ import annotations

import hashlib
import hmac
import json
import os
import secrets
import tempfile
import time
from pathlib import Path
from threading import Lock

AUTH_FILE = "auth.json"
MIN_PASSWORD_LEN = 8
MAX_PASSWORD_LEN = 128

_SCRYPT = {"n": 2 ** 15, "r": 8, "p": 1}
_SCRYPT_MAXMEM = 128 * 1024 * 1024
_SALT_BYTES = 16

# Recovery key: 20 characters without look-alikes (no 0/O, 1/I/L), shown as XXXX-XXXX-XXXX-XXXX-XXXX.
_KEY_ALPHABET = "ABCDEFGHJKMNPQRSTUVWXYZ23456789"
_KEY_LENGTH = 20
_KEY_GROUP = 4

# After this many consecutive wrong attempts every further one is delayed.
FREE_ATTEMPTS = 5
_BASE_DELAY_SECONDS = 30
_MAX_DELAY_SECONDS = 15 * 60

_lock = Lock()


class AuthError(Exception):
    """A rule of the password flow was broken; ``args[0]`` is a Ukrainian message."""


class LockedError(AuthError):
    """Too many wrong attempts; ``seconds`` is the remaining wait."""

    def __init__(self, seconds: int) -> None:
        super().__init__(f"Забагато спроб. Спробуйте через {seconds} с")
        self.seconds = seconds


# ------------------------------------------------------------------ helpers

def _path(data_dir: Path) -> Path:
    return Path(data_dir) / AUTH_FILE


def _derive(secret: str, salt: bytes, params: dict) -> bytes:
    return hashlib.scrypt(secret.encode("utf-8"), salt=salt, n=params["n"], r=params["r"],
                          p=params["p"], maxmem=_SCRYPT_MAXMEM, dklen=32)


def _make_entry(secret: str) -> dict:
    salt = secrets.token_bytes(_SALT_BYTES)
    return {"salt": salt.hex(), "hash": _derive(secret, salt, _SCRYPT).hex()}


def _check_entry(secret: str, entry: dict, params: dict) -> bool:
    try:
        salt = bytes.fromhex(entry["salt"])
        expected = bytes.fromhex(entry["hash"])
    except (KeyError, ValueError, TypeError):
        return False
    return hmac.compare_digest(_derive(secret, salt, params), expected)


def normalize_recovery_key(key: str) -> str:
    """Upper-case, without spaces and dashes: the form that is hashed and compared."""
    return "".join(ch for ch in (key or "").upper() if ch not in " -\t\r\n")


def generate_recovery_key() -> str:
    raw = "".join(secrets.choice(_KEY_ALPHABET) for _ in range(_KEY_LENGTH))
    return "-".join(raw[i:i + _KEY_GROUP] for i in range(0, _KEY_LENGTH, _KEY_GROUP))


def validate_password(password: str) -> None:
    """Raise ``AuthError`` with a doctor-facing message if the password is not acceptable."""
    if not isinstance(password, str) or len(password) < MIN_PASSWORD_LEN:
        raise AuthError(f"Пароль має містити щонайменше {MIN_PASSWORD_LEN} символів")
    if len(password) > MAX_PASSWORD_LEN:
        raise AuthError(f"Пароль не може бути довшим за {MAX_PASSWORD_LEN} символів")
    if not password.strip():
        raise AuthError("Пароль не може складатися лише з пробілів")


def _load(data_dir: Path) -> dict | None:
    try:
        data = json.loads(_path(data_dir).read_text(encoding="utf-8"))
    except FileNotFoundError:
        return None
    except (OSError, ValueError):
        # File exists but is unreadable or damaged: treat as "set", never as "empty",
        # so a damaged file cannot be used to skip the password.
        return {"corrupt": True}
    return data if isinstance(data, dict) else {"corrupt": True}


def _save(data_dir: Path, data: dict) -> None:
    target = _path(data_dir)
    fd, tmp_name = tempfile.mkstemp(dir=data_dir, prefix=".auth-", suffix=".tmp")
    tmp = Path(tmp_name)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            json.dump(data, handle)
            handle.flush()
            os.fsync(handle.fileno())
        os.chmod(tmp, 0o600)
        os.replace(tmp, target)
    finally:
        tmp.unlink(missing_ok=True)


def _remaining_lock(data: dict, now: float) -> int:
    until = data.get("locked_until") or 0
    return max(0, int(until - now + 0.999)) if until > now else 0


# ------------------------------------------------------------------ public API

def is_set(data_dir: Path) -> bool:
    """True if a password was created (a damaged file also counts as "set")."""
    return _load(data_dir) is not None


def locked_seconds(data_dir: Path, now: float | None = None) -> int:
    data = _load(data_dir)
    if not data or data.get("corrupt"):
        return 0
    return _remaining_lock(data, time.time() if now is None else now)


def create(data_dir: Path, password: str) -> str:
    """Create the password for the first time and return the recovery key (shown once)."""
    validate_password(password)
    with _lock:
        if _load(data_dir) is not None:
            raise AuthError("Пароль уже встановлено")
        return _write_new(data_dir, password)


def _write_new(data_dir: Path, password: str) -> str:
    key = generate_recovery_key()
    _save(data_dir, {
        "version": 1,
        "password": _make_entry(password),
        "recovery": _make_entry(normalize_recovery_key(key)),
        "scrypt": dict(_SCRYPT),
        "failed": 0,
        "locked_until": 0,
    })
    return key


def _register_failure(data_dir: Path, data: dict, now: float) -> None:
    failed = int(data.get("failed", 0)) + 1
    data["failed"] = failed
    if failed >= FREE_ATTEMPTS:
        delay = min(_BASE_DELAY_SECONDS * 2 ** (failed - FREE_ATTEMPTS), _MAX_DELAY_SECONDS)
        data["locked_until"] = now + delay
    _save(data_dir, data)


def _guard_attempt(data: dict | None, now: float) -> dict:
    if data is None:
        raise AuthError("Пароль ще не встановлено")
    if data.get("corrupt") or "password" not in data or "recovery" not in data:
        raise AuthError("Файл пароля пошкоджено. Зверніться до адміністратора або відновіть дані")
    remaining = _remaining_lock(data, now)
    if remaining:
        raise LockedError(remaining)
    return data


def verify(data_dir: Path, password: str, now: float | None = None) -> None:
    """Return normally if the password is right; otherwise raise ``AuthError``."""
    now = time.time() if now is None else now
    with _lock:
        data = _guard_attempt(_load(data_dir), now)
        params = data.get("scrypt") or _SCRYPT
        if _check_entry(password or "", data["password"], params):
            if data.get("failed") or data.get("locked_until"):
                data["failed"], data["locked_until"] = 0, 0
                _save(data_dir, data)
            return
        _register_failure(data_dir, data, now)
        left = _remaining_lock(data, now)
        if left:
            raise LockedError(left)
        raise AuthError("Неправильний пароль")


def reset(data_dir: Path, recovery_key: str, new_password: str, now: float | None = None) -> str:
    """Set a new password using the recovery key; return a NEW recovery key.

    The old recovery key stops working. Wrong keys count as failed attempts too.
    """
    now = time.time() if now is None else now
    validate_password(new_password)
    with _lock:
        data = _guard_attempt(_load(data_dir), now)
        params = data.get("scrypt") or _SCRYPT
        if not _check_entry(normalize_recovery_key(recovery_key), data["recovery"], params):
            _register_failure(data_dir, data, now)
            left = _remaining_lock(data, now)
            if left:
                raise LockedError(left)
            raise AuthError("Неправильний ключ відновлення")
        return _write_new(data_dir, new_password)
