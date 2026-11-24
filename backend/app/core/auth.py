"""Password login with server-side sessions in Postgres. The browser only holds a random session ID in an HttpOnly cookie."""

import hashlib
import hmac
import os
import secrets
from typing import Any

import psycopg
from fastapi import Cookie, HTTPException, status
from psycopg.rows import dict_row

COOKIE_NAME = "sid"
SESSION_DAYS = 7


def cookie_secure() -> bool:
    # Read per call because main.py loads .env after imports. Safari drops Secure cookies on http://localhost; set COOKIE_SECURE=0 in local .env only.
    return os.getenv("COOKIE_SECURE", "1") != "0"


CREATE_AUTH = """
CREATE TABLE IF NOT EXISTS users (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    email text NOT NULL UNIQUE,
    password_hash text NOT NULL,
    created_at timestamptz NOT NULL DEFAULT now()
);
CREATE TABLE IF NOT EXISTS sessions (
    id_hash text PRIMARY KEY,
    user_id bigint NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    expires_at timestamptz NOT NULL
);
"""

# OWASP minimum for scrypt: N=2^17, r=8, p=1 (needs 128 MB, above hashlib's 32 MB default cap).
SCRYPT = {"n": 2**17, "r": 8, "p": 1, "maxmem": 2**28}


def hash_password(password: str) -> str:
    salt = secrets.token_bytes(16)
    key = hashlib.scrypt(password.encode(), salt=salt, **SCRYPT)
    # shortcut: parameters are not stored in the hash, so changing SCRYPT invalidates every password; add a version prefix before tuning it.
    return f"{salt.hex()}${key.hex()}"


def verify_password(password: str, stored: str) -> bool:
    salt, key = stored.split("$")
    candidate = hashlib.scrypt(password.encode(), salt=bytes.fromhex(salt), **SCRYPT)
    return hmac.compare_digest(candidate, bytes.fromhex(key))


# Verified against when the email is unknown, so a login takes as long whether or not the account exists.
_DUMMY_HASH = hash_password(secrets.token_hex(16))


def _hash_token(token: str) -> str:
    # The table stores only a hash, so a leaked database cannot be replayed as live sessions.
    return hashlib.sha256(token.encode()).hexdigest()


def _connect() -> psycopg.Connection:
    connection = psycopg.connect(row_factory=dict_row)
    connection.execute(CREATE_AUTH)
    return connection


def create_user(email: str, password: str) -> dict[str, Any]:
    """Raises psycopg.errors.UniqueViolation when the email is taken."""
    password_hash = hash_password(password)
    with _connect() as connection:
        return connection.execute(
            "INSERT INTO users (email, password_hash) VALUES (%s, %s) RETURNING id, email",
            (email, password_hash),
        ).fetchone()


def authenticate(email: str, password: str) -> dict[str, Any] | None:
    with _connect() as connection:
        row = connection.execute("SELECT id, email, password_hash FROM users WHERE email = %s", (email,)).fetchone()
    matches = verify_password(password, row["password_hash"] if row else _DUMMY_HASH)
    if not (row and matches):
        return None
    return {"id": row["id"], "email": row["email"]}


def create_session(user_id: int) -> str:
    """Always a fresh ID, so a session planted before login is never promoted."""
    token = secrets.token_urlsafe(32)
    with _connect() as connection:
        connection.execute("DELETE FROM sessions WHERE user_id = %s AND expires_at <= now()", (user_id,))
        connection.execute(
            "INSERT INTO sessions (id_hash, user_id, expires_at) VALUES (%s, %s, now() + make_interval(days => %s))",
            (_hash_token(token), user_id, SESSION_DAYS),
        )
    return token


def delete_session(token: str) -> None:
    with _connect() as connection:
        connection.execute("DELETE FROM sessions WHERE id_hash = %s", (_hash_token(token),))


def current_user(sid: str | None = Cookie(default=None)) -> dict[str, Any]:
    """FastAPI dependency: the logged-in user, or 401."""
    if not sid:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Log in to continue.")
    try:
        with _connect() as connection:
            user = connection.execute(
                "SELECT u.id, u.email FROM sessions s JOIN users u ON u.id = s.user_id"
                " WHERE s.id_hash = %s AND s.expires_at > now()",
                (_hash_token(sid),),
            ).fetchone()
    except psycopg.Error as err:
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, "Sign-in is unavailable. Try again in a moment.") from err
    if not user:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Your session has ended. Log in again.")
    return user
