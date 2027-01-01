"""User accounts: create user, log in, forgot password, reset password.

Uses only the Python standard library. Run `python3 auth.py` for a menu.
"""

import getpass
import hashlib
import hmac
import secrets
import sqlite3
import time

HASH_ITERATIONS = 600_000
MIN_PASSWORD_LENGTH = 8
RESET_TOKEN_LIFETIME = 15 * 60  # seconds


class AuthError(Exception):
    """A problem that is safe to show to the user."""


def print_reset_email(email, username, token):
    """Stand-in for real email. Replace this with your email provider."""
    print(f"\n--- Email to {email} ---")
    print(f"Hi {username}, your password reset code is:\n{token}")
    print(f"It expires in {RESET_TOKEN_LIFETIME // 60} minutes.\n---")


def _hash_password(password, salt):
    return hashlib.pbkdf2_hmac("sha256", password.encode(), salt, HASH_ITERATIONS)


def _hash_token(token):
    # Reset tokens are long and random, so a fast hash is enough here.
    return hashlib.sha256(token.encode()).hexdigest()


def _check_password_rules(password):
    if len(password) < MIN_PASSWORD_LENGTH:
        raise AuthError(f"Password must be at least {MIN_PASSWORD_LENGTH} characters.")


class AuthService:
    def __init__(self, db_path="users.db", send_reset=print_reset_email):
        self.send_reset = send_reset
        self.db = sqlite3.connect(db_path)
        self.db.executescript(
            """
            CREATE TABLE IF NOT EXISTS users (
                id            INTEGER PRIMARY KEY,
                username      TEXT NOT NULL UNIQUE COLLATE NOCASE,
                email         TEXT NOT NULL UNIQUE COLLATE NOCASE,
                salt          BLOB NOT NULL,
                password_hash BLOB NOT NULL
            );
            -- One row per user, so a new request replaces the old token.
            CREATE TABLE IF NOT EXISTS reset_tokens (
                user_id    INTEGER PRIMARY KEY REFERENCES users(id),
                token_hash TEXT NOT NULL UNIQUE,
                expires_at REAL NOT NULL
            );
            """
        )

    def close(self):
        self.db.close()

    def create_user(self, username, email, password):
        username, email = username.strip(), email.strip()
        if not username:
            raise AuthError("Username is required.")
        if "@" not in email:
            raise AuthError("A valid email is required.")
        _check_password_rules(password)

        salt = secrets.token_bytes(16)
        try:
            with self.db:
                self.db.execute(
                    "INSERT INTO users (username, email, salt, password_hash)"
                    " VALUES (?, ?, ?, ?)",
                    (username, email, salt, _hash_password(password, salt)),
                )
        except sqlite3.IntegrityError:
            raise AuthError("That username or email is already in use.") from None

    def login(self, username, password):
        """Return True if the username and password match."""
        row = self.db.execute(
            "SELECT salt, password_hash FROM users WHERE username = ?",
            (username.strip(),),
        ).fetchone()
        # Hash even for unknown users, so timing doesn't reveal who exists.
        salt, expected = row or (b"\0" * 16, b"")
        return hmac.compare_digest(_hash_password(password, salt), expected)

    def forgot_password(self, username):
        """Send a one-time reset token if the user exists.

        Returns nothing either way: callers should show the same message
        whether or not the account exists.
        """
        row = self.db.execute(
            "SELECT id, username, email FROM users WHERE username = ?",
            (username.strip(),),
        ).fetchone()
        if row is None:
            return
        user_id, name, email = row
        token = secrets.token_urlsafe(32)
        with self.db:
            self.db.execute(
                "INSERT OR REPLACE INTO reset_tokens (user_id, token_hash, expires_at)"
                " VALUES (?, ?, ?)",
                (user_id, _hash_token(token), time.time() + RESET_TOKEN_LIFETIME),
            )
        self.send_reset(email, name, token)

    def reset_password(self, token, new_password):
        """Set a new password using a token from forgot_password.

        Returns the username, so the caller can end that user's sessions.
        """
        _check_password_rules(new_password)
        salt = secrets.token_bytes(16)
        new_hash = _hash_password(new_password, salt)
        token_hash = _hash_token(token.strip())

        with self.db:
            row = self.db.execute(
                "SELECT user_id FROM reset_tokens"
                " WHERE token_hash = ? AND expires_at > ?",
                (token_hash, time.time()),
            ).fetchone()
            # Deleting the token first guarantees it can only be used once.
            if row is None or not self.db.execute(
                "DELETE FROM reset_tokens WHERE token_hash = ?", (token_hash,)
            ).rowcount:
                raise AuthError("Reset code is invalid or has expired.")
            self.db.execute(
                "UPDATE users SET salt = ?, password_hash = ? WHERE id = ?",
                (salt, new_hash, row[0]),
            )
            return self.db.execute(
                "SELECT username FROM users WHERE id = ?", (row[0],)
            ).fetchone()[0]


def _ask_new_password():
    password = getpass.getpass("New password: ")
    if password != getpass.getpass("Confirm password: "):
        raise AuthError("Passwords do not match.")
    return password


def main():
    auth = AuthService()
    while True:
        print("\n1) Create user  2) Log in  3) Forgot password  4) Reset password  5) Quit")
        choice = input("Choose: ").strip()
        try:
            if choice == "1":
                username = input("Username: ")
                email = input("Email: ")
                auth.create_user(username, email, _ask_new_password())
                print("User created.")
            elif choice == "2":
                username = input("Username: ")
                ok = auth.login(username, getpass.getpass("Password: "))
                print("Logged in." if ok else "Wrong username or password.")
            elif choice == "3":
                auth.forgot_password(input("Username: "))
                print("If that account exists, a reset code has been sent.")
            elif choice == "4":
                token = input("Reset code: ")
                auth.reset_password(token, _ask_new_password())
                print("Password changed.")
            elif choice == "5":
                break
            else:
                print("Please enter a number from 1 to 5.")
        except AuthError as error:
            print(f"Error: {error}")
    auth.close()


if __name__ == "__main__":
    try:
        main()
    except (KeyboardInterrupt, EOFError):
        print()
