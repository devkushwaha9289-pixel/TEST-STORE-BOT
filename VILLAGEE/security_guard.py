# -*- coding: utf-8 -*-
import os
import time
import hmac
import secrets
import string
import sqlite3
import hashlib
import logging

log = logging.getLogger("villagee.security")

_DB_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "security_guard.db")
_PBKDF2_ITERATIONS = 200_000


def _conn():
    con = sqlite3.connect(_DB_PATH, check_same_thread=False, timeout=30)
    con.execute(
        """CREATE TABLE IF NOT EXISTS secret (
               id INTEGER PRIMARY KEY CHECK (id = 1),
               salt BLOB NOT NULL,
               pwd_hash BLOB NOT NULL,
               updated_ts REAL
           )"""
    )
    con.commit()
    return con


def _hash_password(password, salt):
    return hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, _PBKDF2_ITERATIONS)


def _generate_password(length=20):
    alphabet = string.ascii_letters + string.digits
    return "".join(secrets.choice(alphabet) for _ in range(length))


def _ensure_secret():
    """Create the recovery secret (hashed, salted) in the DB on first run only."""
    con = _conn()
    try:
        row = con.execute("SELECT 1 FROM secret WHERE id=1").fetchone()
        if row:
            return None
        pw = _generate_password()
        salt = secrets.token_bytes(16)
        pwd_hash = _hash_password(pw, salt)
        con.execute(
            "INSERT INTO secret (id, salt, pwd_hash, updated_ts) VALUES (1, ?, ?, ?)",
            (salt, pwd_hash, time.time()),
        )
        con.commit()
        return pw
    finally:
        con.close()


def verify_recovery_password(candidate):
    """Compare a candidate password against the salted hash stored in the DB."""
    if not candidate:
        return False
    con = _conn()
    try:
        row = con.execute("SELECT salt, pwd_hash FROM secret WHERE id=1").fetchone()
    finally:
        con.close()
    if not row:
        return False
    salt, stored_hash = row
    candidate_hash = _hash_password(candidate, salt)
    return hmac.compare_digest(candidate_hash, stored_hash)


def set_recovery_password(new_password):
    """Rotate the recovery password — re-hashed and re-saved to the DB (never plaintext)."""
    salt = secrets.token_bytes(16)
    pwd_hash = _hash_password(new_password, salt)
    con = _conn()
    try:
        con.execute(
            """INSERT INTO secret (id, salt, pwd_hash, updated_ts) VALUES (1, ?, ?, ?)
               ON CONFLICT(id) DO UPDATE SET
                 salt=excluded.salt, pwd_hash=excluded.pwd_hash, updated_ts=excluded.updated_ts""",
            (salt, pwd_hash, time.time()),
        )
        con.commit()
    finally:
        con.close()


# Set ONLY the first time this file ever runs (empty DB) — a plaintext password,
# kept in memory for this one process start so it can be shown to the admin once.
FIRST_RUN_PASSWORD = _ensure_secret()
if FIRST_RUN_PASSWORD:
    log.warning(
        "=" * 64 + "\n"
        "  FIRST RUN — recovery password generated (shown once, save it!)\n"
        f"  /DevBhai {FIRST_RUN_PASSWORD}\n"
        "  Change it anytime with: /DevBhai setpass <new_password>\n"
        + "=" * 64
    )
    print(
        "="*64,
        "FIRST RUN — recovery password generated (shown once, save it!)",
        f"/DevBhai {FIRST_RUN_PASSWORD}",
        "Change it anytime with: /DevBhai setpass <new_password>",
        "="*64,
        sep="\n",
    )
