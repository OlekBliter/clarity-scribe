"""Tests for the doctor password flow (no Qt, no ML): python -m unittest tests.test_auth_store"""
import json
import tempfile
import unittest
from pathlib import Path

from src.services.facade import auth_store as a


class AuthStoreTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self._tmp.name)

    def tearDown(self):
        self._tmp.cleanup()

    def test_first_launch_has_no_password(self):
        self.assertFalse(a.is_set(self.dir))
        self.assertEqual(a.locked_seconds(self.dir), 0)

    def test_create_and_verify(self):
        key = a.create(self.dir, "correct horse")
        self.assertTrue(a.is_set(self.dir))
        a.verify(self.dir, "correct horse")
        with self.assertRaises(a.AuthError):
            a.verify(self.dir, "wrong password")
        self.assertRegex(key, r"^([A-Z2-9]{4}-){4}[A-Z2-9]{4}$")

    def test_secrets_are_not_stored_in_plain_text(self):
        key = a.create(self.dir, "correct horse")
        raw = (self.dir / a.AUTH_FILE).read_text(encoding="utf-8")
        self.assertNotIn("correct horse", raw)
        self.assertNotIn(key.replace("-", ""), raw)
        self.assertNotIn(key, raw)

    def test_validation(self):
        for bad in ("", "short", "       ", "x" * 129):
            with self.assertRaises(a.AuthError, msg=repr(bad)):
                a.create(self.dir, bad)
        self.assertFalse(a.is_set(self.dir))

    def test_cannot_create_twice(self):
        a.create(self.dir, "first password")
        with self.assertRaises(a.AuthError):
            a.create(self.dir, "second password")
        a.verify(self.dir, "first password")

    def test_unicode_password(self):
        a.create(self.dir, "Пароль-лікаря-2026")
        a.verify(self.dir, "Пароль-лікаря-2026")

    def test_lockout_after_five_failures_and_persists(self):
        a.create(self.dir, "correct horse")
        t = 1000.0
        for _ in range(a.FREE_ATTEMPTS - 1):
            with self.assertRaises(a.AuthError) as ctx:
                a.verify(self.dir, "nope nope", now=t)
            self.assertNotIsInstance(ctx.exception, a.LockedError)
        with self.assertRaises(a.LockedError) as ctx:      # 5th failure starts the delay
            a.verify(self.dir, "nope nope", now=t)
        self.assertEqual(ctx.exception.seconds, 30)
        # Even the right password is refused during the delay; state survives a "restart".
        with self.assertRaises(a.LockedError):
            a.verify(self.dir, "correct horse", now=t + 10)
        self.assertGreater(a.locked_seconds(self.dir, now=t + 10), 0)
        a.verify(self.dir, "correct horse", now=t + 31)     # delay is over
        self.assertEqual(json.loads((self.dir / a.AUTH_FILE).read_text())["failed"], 0)

    def test_delay_grows_and_is_capped(self):
        a.create(self.dir, "correct horse")
        t = 0.0
        delays = []
        for _ in range(12):
            try:
                a.verify(self.dir, "nope nope", now=t)
            except a.LockedError as exc:
                delays.append(exc.seconds)
                t += exc.seconds + 1
            except a.AuthError:
                pass
        self.assertEqual(delays[:3], [30, 60, 120])
        self.assertEqual(max(delays), 15 * 60)

    def test_reset_with_recovery_key(self):
        key = a.create(self.dir, "old password")
        new_key = a.reset(self.dir, key.lower().replace("-", " "), "new password")
        self.assertNotEqual(key, new_key)
        a.verify(self.dir, "new password")
        with self.assertRaises(a.AuthError):
            a.verify(self.dir, "old password")
        with self.assertRaises(a.AuthError):                 # the old key is dead
            a.reset(self.dir, key, "another password")
        a.reset(self.dir, new_key, "third password")
        a.verify(self.dir, "third password")

    def test_reset_rejects_wrong_key_and_weak_password(self):
        key = a.create(self.dir, "old password")
        with self.assertRaises(a.AuthError):
            a.reset(self.dir, "AAAA-AAAA-AAAA-AAAA-AAAA", "new password")
        with self.assertRaises(a.AuthError):
            a.reset(self.dir, key, "short")
        a.verify(self.dir, "old password")                   # nothing changed

    def test_wrong_recovery_keys_are_rate_limited(self):
        a.create(self.dir, "old password")
        for _ in range(a.FREE_ATTEMPTS - 1):
            with self.assertRaises(a.AuthError):
                a.reset(self.dir, "AAAA-AAAA-AAAA-AAAA-AAAA", "new password", now=5.0)
        with self.assertRaises(a.LockedError):
            a.reset(self.dir, "AAAA-AAAA-AAAA-AAAA-AAAA", "new password", now=5.0)

    def test_damaged_file_does_not_unlock(self):
        (self.dir / a.AUTH_FILE).write_text("{not json", encoding="utf-8")
        self.assertTrue(a.is_set(self.dir))                  # never "first launch"
        with self.assertRaises(a.AuthError):
            a.verify(self.dir, "anything goes")
        with self.assertRaises(a.AuthError):
            a.create(self.dir, "anything goes")

    def test_verify_without_password(self):
        with self.assertRaises(a.AuthError):
            a.verify(self.dir, "whatever pass")


if __name__ == "__main__":
    unittest.main()
