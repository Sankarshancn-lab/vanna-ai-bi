"""Transactional MFA and work-email enrollment for the existing opaque sessions."""

from __future__ import annotations

import secrets
import sqlite3
from dataclasses import dataclass
from typing import TYPE_CHECKING

from api.auth.enterprise import (
    check_password_policy,
    enrollment_nonce,
    key_available,
    key_material,
    match_step,
    normalize_email,
    recovery_digest,
    secret_text,
    totp_secret,
)
from api.auth.security import AuthError, new_token, token_digest, verify_password

if TYPE_CHECKING:
    from api.auth.store import AuthStore, Session

TABLES = {
    "mfa_credentials",
    "mfa_enrollment",
    "mfa_challenges",
    "mfa_recovery",
    "trusted_devices",
}
MIGRATION = (
    "ALTER TABLE users ADD COLUMN work_email TEXT",
    "CREATE UNIQUE INDEX users_email_idx ON users(work_email)",
    """CREATE TABLE mfa_credentials (
        user_id TEXT PRIMARY KEY REFERENCES users(id) ON DELETE CASCADE,
        nonce TEXT NOT NULL, last_step INTEGER NOT NULL
    )""",
    """CREATE TABLE mfa_enrollment (
        user_id TEXT PRIMARY KEY REFERENCES users(id) ON DELETE CASCADE,
        nonce TEXT NOT NULL, session_hash TEXT NOT NULL, expires_at INTEGER NOT NULL
    )""",
    """CREATE TABLE mfa_challenges (
        token_hash TEXT PRIMARY KEY,
        user_id TEXT UNIQUE NOT NULL REFERENCES users(id) ON DELETE CASCADE,
        expires_at INTEGER NOT NULL
    )""",
    """CREATE TABLE mfa_recovery (
        digest TEXT PRIMARY KEY,
        user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE
    )""",
    """CREATE TABLE trusted_devices (
        token_hash TEXT PRIMARY KEY,
        user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
        expires_at INTEGER NOT NULL
    )""",
)

TRUST_SECONDS = 30 * 24 * 60 * 60


@dataclass(frozen=True)
class Challenge:
    challenge_id: str
    expires_at: int
    trust_available: bool


def assign_email(conn: sqlite3.Connection, user_id: str, email: str | None) -> None:
    normalized = normalize_email(email) if email else None
    if (
        normalized
        and conn.execute(
            "SELECT 1 FROM users WHERE work_email=? AND id<>?", (normalized, user_id)
        ).fetchone()
    ):
        raise AuthError(409, "email_exists", "That email is already assigned.")
    conn.execute("UPDATE users SET work_email=? WHERE id=?", (normalized, user_id))


def update_email(store: AuthStore, actor: str, user_id: str, email: str | None):
    from api.auth.store import _user

    with store.connection(write=True) as conn:
        store._admin(conn, actor)
        original = store._find(conn, user_id)
        assign_email(conn, user_id, email)
        fresh = store._find(conn, user_id)
        if original["work_email"] != fresh["work_email"]:
            revoke_security(conn, user_id)
            conn.execute("DELETE FROM sessions WHERE user_id=?", (user_id,))
        return _user(fresh)


def revoke_security(conn: sqlite3.Connection, user_id: str) -> None:
    for table in ("mfa_enrollment", "mfa_challenges", "trusted_devices"):
        conn.execute(f"DELETE FROM {table} WHERE user_id=?", (user_id,))


def needs_challenge(store: AuthStore, conn, user_id: str, trusted: str | None) -> bool:
    if not conn.execute(
        "SELECT 1 FROM mfa_credentials WHERE user_id=?", (user_id,)
    ).fetchone():
        return False
    digest = token_digest(trusted)
    if (
        store.settings.secure_cookie
        and digest
        and conn.execute(
            "SELECT 1 FROM trusted_devices WHERE token_hash=? "
            "AND user_id=? AND expires_at>?",
            (digest, user_id, store.now()),
        ).fetchone()
    ):
        return False
    return True


def create_challenge(store: AuthStore, conn, user_id: str, previous: str | None):
    now = store.now()
    token = new_token()
    conn.execute(
        "DELETE FROM mfa_challenges WHERE expires_at<=? OR user_id=?", (now, user_id)
    )
    conn.execute(
        "INSERT INTO mfa_challenges VALUES (?,?,?)",
        (token_digest(token), user_id, now + 300),
    )
    previous_digest = token_digest(previous)
    if previous_digest:
        conn.execute("DELETE FROM sessions WHERE token_hash=?", (previous_digest,))
    return Challenge(token, now + 300, store.settings.secure_cookie)


def _check_factor(
    store: AuthStore, conn, user_id: str, code: str, recovery: bool
) -> None:
    if recovery:
        removed = conn.execute(
            "DELETE FROM mfa_recovery WHERE digest=? AND user_id=?",
            (recovery_digest(code), user_id),
        ).rowcount
        if removed:
            return
    else:
        row = conn.execute(
            "SELECT * FROM mfa_credentials WHERE user_id=?", (user_id,)
        ).fetchone()
        if row:
            secret = totp_secret(
                key_material(store.settings.key_path), user_id, row["nonce"]
            )
            step = match_step(secret, code, store.now(), row["last_step"])
            if step is not None:
                conn.execute(
                    "UPDATE mfa_credentials SET last_step=? WHERE user_id=?",
                    (step, user_id),
                )
                return
    raise AuthError(
        401, "invalid_factor", "Incorrect or already-used verification code."
    )


def verify_challenge(
    store: AuthStore,
    token: str,
    code: str,
    recovery: bool,
    trust: bool,
    address: str,
    previous: str | None,
):
    digest = token_digest(token)
    with store.connection() as conn:
        row = conn.execute(
            "SELECT * FROM mfa_challenges WHERE token_hash=?", (digest,)
        ).fetchone()
    if not row or row["expires_at"] <= store.now():
        raise AuthError(
            401, "challenge_expired", "Verification expired. Sign in again."
        )
    # Account and IP limit persists across new challenges.
    store._reserve_attempt("mfa:" + row["user_id"], address)
    with store.connection(write=True) as conn:
        current = conn.execute(
            "SELECT * FROM mfa_challenges WHERE token_hash=?", (digest,)
        ).fetchone()
        if not current or current["expires_at"] <= store.now():
            raise AuthError(
                401, "challenge_expired", "Verification expired. Sign in again."
            )
        fresh = store._find(conn, current["user_id"])
        if not fresh["active"]:
            raise AuthError(
                401, "challenge_expired", "Verification expired. Sign in again."
            )
        check_password_policy(fresh["work_email"], store.settings)
        if not conn.execute(
            "SELECT 1 FROM mfa_credentials WHERE user_id=?", (fresh["id"],)
        ).fetchone():
            raise AuthError(
                401, "challenge_expired", "Verification expired. Sign in again."
            )
        _check_factor(store, conn, fresh["id"], code, recovery)
        conn.execute("DELETE FROM mfa_challenges WHERE token_hash=?", (digest,))
        device = None
        if trust and not recovery and store.settings.secure_cookie:
            device = new_token()
            conn.execute(
                "DELETE FROM trusted_devices WHERE expires_at<=?", (store.now(),)
            )
            conn.execute(
                "DELETE FROM trusted_devices WHERE user_id=? AND token_hash NOT IN "
                "(SELECT token_hash FROM trusted_devices WHERE user_id=? "
                "ORDER BY expires_at DESC, rowid DESC LIMIT 4)",
                (fresh["id"], fresh["id"]),
            )
            conn.execute(
                "INSERT INTO trusted_devices VALUES (?,?,?)",
                (token_digest(device), fresh["id"], store.now() + TRUST_SECONDS),
            )
        token, session = store.issue_session(conn, fresh, previous)
        return token, session, device


def _valid_session(store: AuthStore, conn, session: Session):
    fresh = store._find(conn, session.user.id)
    present = conn.execute(
        "SELECT 1 FROM sessions WHERE token_hash=? AND user_id=? "
        "AND expires_at>? AND last_seen>?",
        (
            session.token_hash,
            fresh["id"],
            store.now(),
            store.now() - store.settings.idle_seconds,
        ),
    ).fetchone()
    if not present or not fresh["active"] or fresh["must_change"]:
        raise AuthError(
            403, "reauth_required", "Sign in with your permanent password first."
        )
    check_password_policy(fresh["work_email"], store.settings)
    return fresh


def status(store: AuthStore, session: Session) -> dict:
    with store.connection() as conn:
        enabled = bool(
            conn.execute(
                "SELECT 1 FROM mfa_credentials WHERE user_id=?", (session.user.id,)
            ).fetchone()
        )
        count = conn.execute(
            "SELECT COUNT(*) FROM mfa_recovery WHERE user_id=?", (session.user.id,)
        ).fetchone()[0]
        trusted = conn.execute(
            "SELECT COUNT(*) FROM trusted_devices WHERE user_id=? AND expires_at>?",
            (session.user.id, store.now()),
        ).fetchone()[0]
    return {
        "enabled": enabled,
        "configured": key_available(store.settings.key_path),
        "recovery_remaining": count,
        "trusted_devices": trusted,
    }


def start_enrollment(store: AuthStore, session: Session, password: str, address: str):
    store._reserve_attempt(session.user.username, address)
    master = key_material(store.settings.key_path)
    with store.connection() as conn:
        old = _valid_session(store, conn, session)
    if not verify_password(password, old["password_hash"]):
        raise AuthError(422, "incorrect_password", "The current password is incorrect.")
    nonce = enrollment_nonce()
    with store.connection(write=True) as conn:
        fresh = _valid_session(store, conn, session)
        if old["password_hash"] != fresh["password_hash"]:
            raise AuthError(401, "session_expired", "Sign in again.")
        if conn.execute(
            "SELECT 1 FROM mfa_credentials WHERE user_id=?", (fresh["id"],)
        ).fetchone():
            raise AuthError(
                409, "mfa_enabled", "Authenticator protection is already enabled."
            )
        conn.execute(
            "INSERT OR REPLACE INTO mfa_enrollment VALUES (?,?,?,?)",
            (fresh["id"], nonce, session.token_hash, store.now() + 600),
        )
    return {
        "secret": secret_text(totp_secret(master, session.user.id, nonce)),
        "expires_at": store.now() + 600,
    }


def confirm_enrollment(store: AuthStore, session: Session, code: str, address: str):
    store._reserve_attempt("mfa:" + session.user.id, address)
    with store.connection(write=True) as conn:
        fresh = _valid_session(store, conn, session)
        pending = conn.execute(
            "SELECT * FROM mfa_enrollment WHERE user_id=? "
            "AND session_hash=? AND expires_at>?",
            (fresh["id"], session.token_hash, store.now()),
        ).fetchone()
        if not pending:
            raise AuthError(409, "setup_expired", "Start authenticator setup again.")
        secret = totp_secret(
            key_material(store.settings.key_path), fresh["id"], pending["nonce"]
        )
        step = match_step(secret, code, store.now(), -1)
        if step is None:
            raise AuthError(
                422, "invalid_factor", "Check the authenticator code and try again."
            )
        codes = [secrets.token_hex(10) for _ in range(8)]
        conn.execute(
            "INSERT INTO mfa_credentials VALUES (?,?,?)",
            (fresh["id"], pending["nonce"], step),
        )
        conn.executemany(
            "INSERT INTO mfa_recovery VALUES (?,?)",
            [(recovery_digest(value), fresh["id"]) for value in codes],
        )
        revoke_security(conn, fresh["id"])
        conn.execute(
            "DELETE FROM sessions WHERE user_id=? AND token_hash<>?",
            (fresh["id"], session.token_hash),
        )
        return {"recovery_codes": codes}


def disable_mfa(
    store: AuthStore,
    session: Session,
    password: str,
    code: str,
    recovery: bool,
    address: str,
):
    store._reserve_attempt(session.user.username, address)
    store._reserve_attempt("mfa:" + session.user.id, address)
    with store.connection() as conn:
        old = _valid_session(store, conn, session)
    if not verify_password(password, old["password_hash"]):
        raise AuthError(422, "incorrect_password", "The current password is incorrect.")
    with store.connection(write=True) as conn:
        fresh = _valid_session(store, conn, session)
        if old["password_hash"] != fresh["password_hash"]:
            raise AuthError(401, "session_expired", "Sign in again.")
        try:
            _check_factor(store, conn, fresh["id"], code, recovery)
        except AuthError as exc:
            if exc.code == "invalid_factor":
                raise AuthError(422, exc.code, exc.message) from exc
            raise
        for table in ("mfa_credentials", "mfa_recovery"):
            conn.execute(f"DELETE FROM {table} WHERE user_id=?", (fresh["id"],))
        revoke_security(conn, fresh["id"])
        conn.execute(
            "DELETE FROM sessions WHERE user_id=? AND token_hash<>?",
            (fresh["id"], session.token_hash),
        )


def revoke_devices(store: AuthStore, session: Session) -> None:
    with store.connection(write=True) as conn:
        fresh = _valid_session(store, conn, session)
        conn.execute("DELETE FROM trusted_devices WHERE user_id=?", (fresh["id"],))
