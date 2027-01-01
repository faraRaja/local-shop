import time
import unittest
from unittest import mock

from auth import RESET_TOKEN_LIFETIME, AuthError, AuthService


class AuthTests(unittest.TestCase):
    def setUp(self):
        self.sent = []
        self.auth = AuthService(":memory:", lambda *args: self.sent.append(args))
        self.addCleanup(self.auth.close)
        self.auth.create_user("alice", "alice@example.com", "old-password")

    def request_token(self):
        self.auth.forgot_password("alice")
        return self.sent[-1][2]

    def test_login(self):
        self.assertTrue(self.auth.login("alice", "old-password"))
        self.assertFalse(self.auth.login("alice", "wrong-password"))
        self.assertFalse(self.auth.login("nobody", "old-password"))

    def test_invalid_or_duplicate_users_rejected(self):
        for args in [
            ("ALICE", "other@example.com", "long-enough"),
            ("bob", "alice@example.com", "long-enough"),
            ("bob", "bob@example.com", "short"),
            ("bob", "not-an-email", "long-enough"),
            (" ", "bob@example.com", "long-enough"),
        ]:
            with self.subTest(args=args), self.assertRaises(AuthError):
                self.auth.create_user(*args)

    def test_password_is_not_stored_in_plain_text(self):
        self.assertNotIn("old-password", "\n".join(self.auth.db.iterdump()))
        stored = self.auth.db.execute("SELECT password_hash FROM users").fetchone()[0]
        self.assertNotEqual(stored, b"old-password")

    def test_reset_changes_password_and_token_works_once(self):
        token = self.request_token()
        self.auth.reset_password(token, "new-password")
        self.assertTrue(self.auth.login("alice", "new-password"))
        self.assertFalse(self.auth.login("alice", "old-password"))
        with self.assertRaises(AuthError):
            self.auth.reset_password(token, "third-password")

    def test_weak_password_does_not_use_up_token(self):
        token = self.request_token()
        with self.assertRaises(AuthError):
            self.auth.reset_password(token, "short")
        self.auth.reset_password(token, "new-password")

    def test_expired_token_rejected(self):
        token = self.request_token()
        later = time.time() + RESET_TOKEN_LIFETIME + 1
        with mock.patch("auth.time.time", return_value=later):
            with self.assertRaises(AuthError):
                self.auth.reset_password(token, "new-password")

    def test_new_request_cancels_old_token(self):
        old = self.request_token()
        self.request_token()
        with self.assertRaises(AuthError):
            self.auth.reset_password(old, "new-password")

    def test_unknown_user_sends_nothing(self):
        self.auth.forgot_password("nobody")
        self.assertEqual(self.sent, [])


if __name__ == "__main__":
    unittest.main()
