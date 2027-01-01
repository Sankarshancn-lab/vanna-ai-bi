"""Single-use, administrator-issued invitations. No public role assignment."""

from __future__ import annotations

import sqlite3
import uuid
from typing import TYPE_CHECKING

from api.auth import advanced
from api.auth.enterprise import check_password_policy, normalize_email
from api.auth.security import (
    AuthError,
    hash_password,
    new_token,
    token_digest,
    validate_password,
    validate_username,
)

if TYPE_CHECKING:
    from api.auth.store import AuthStore

TABLES = {"invitations"}
MIGRATION = (
    """CREATE TABLE invitations (
        id TEXT PRIMARY KEY,
        token_hash TEXT UNIQUE NOT NULL,
        username TEXT NOT NULL,
        work_email TEXT NOT NULL,
        display_name TEXT NOT NULL,
        role TEXT NOT NULL CHECK(role IN ('viewer','analyst')),
        created_by TEXT NOT NULL REFERENCES users(id),
        created_at INTEGER NOT NULL,
        expires_at INTEGER NOT NULL,
        revoked_at INTEGER,
        redeemed_at INTEGER
    )""",
    "CREATE INDEX invitations_expiry_idx ON invitations(expires_at)",
)
LIFETIME = 24 * 60 * 60
HISTORY_SECONDS = 30 * 24 * 60 * 60


def _invalid() -> AuthError:
    return AuthError(
        400, "invalid_invitation", "Invitation is invalid or no longer available."
    )


def _metadata(row: sqlite3.Row, now: int) -> dict:
    status = (
        "redeemed"
        if row["redeemed_at"] is not None
        else "revoked"
        if row["revoked_at"] is not None
        else "expired"
        if row["expires_at"] <= now
        else "pending"
    )
    return {
        name: row[name]
        for name in (
            "id",
            "username",
            "work_email",
            "display_name",
            "role",
            "created_at",
            "expires_at",
        )
    } | {"status": status}


def _available(conn: sqlite3.Connection, username: str, email: str) -> bool:
    return (
        conn.execute(
            "SELECT 1 FROM users WHERE username=? OR work_email=?", (username, email)
        ).fetchone()
        is None
    )


def create(
    store: AuthStore, actor: str, username: str, email: str, name: str, role: str
) -> dict:
    from api.auth.store import _display_name

    username = validate_username(username)
    email = normalize_email(email)
    name = _display_name(name)
    if role not in {"viewer", "analyst"}:
        raise AuthError(422, "invalid_role", "Invite a Viewer or Analyst.")
    check_password_policy(email, store.settings)
    now = store.now()
    code = new_token()
    identifier = str(uuid.uuid4())
    with store.connection(write=True) as conn:
        store._admin(conn, actor)
        conn.execute(
            "DELETE FROM invitations WHERE expires_at<=?", (now - HISTORY_SECONDS,)
        )
        if not _available(conn, username, email):
            raise AuthError(
                409, "account_exists", "Username or email is already assigned."
            )
        if conn.execute(
            "SELECT 1 FROM invitations WHERE (username=? OR work_email=?) "
            "AND revoked_at IS NULL AND redeemed_at IS NULL AND expires_at>?",
            (username, email, now),
        ).fetchone():
            raise AuthError(
                409,
                "invitation_exists",
                "Revoke the existing invitation before reissuing.",
            )
        count = conn.execute(
            "SELECT COUNT(*) FROM invitations WHERE revoked_at IS NULL "
            "AND redeemed_at IS NULL AND expires_at>?",
            (now,),
        ).fetchone()[0]
        if count >= 100:
            raise AuthError(409, "invitation_limit", "Revoke unused invitations first.")
        conn.execute(
            "INSERT INTO invitations VALUES (?,?,?,?,?,?,?,?,?,NULL,NULL)",
            (
                identifier,
                token_digest(code),
                username,
                email,
                name,
                role,
                actor,
                now,
                now + LIFETIME,
            ),
        )
        row = conn.execute(
            "SELECT * FROM invitations WHERE id=?", (identifier,)
        ).fetchone()
        return _metadata(row, now) | {"invite_code": code}


def list_invitations(store: AuthStore, actor: str) -> list[dict]:
    now = store.now()
    with store.connection() as conn:
        store._admin(conn, actor)
        return [
            _metadata(row, now)
            for row in conn.execute(
                "SELECT * FROM invitations WHERE expires_at>? "
                "ORDER BY (revoked_at IS NULL AND redeemed_at IS NULL "
                "AND expires_at>?) DESC, "
                "created_at DESC, rowid DESC LIMIT 200",
                (now - HISTORY_SECONDS, now),
            )
        ]


def revoke(store: AuthStore, actor: str, identifier: str) -> None:
    with store.connection(write=True) as conn:
        store._admin(conn, actor)
        changed = conn.execute(
            "UPDATE invitations SET revoked_at=? WHERE id=? "
            "AND revoked_at IS NULL AND redeemed_at IS NULL",
            (store.now(), identifier),
        ).rowcount
        if not changed:
            raise AuthError(
                404, "invitation_unavailable", "Invitation is no longer pending."
            )


def _usable(conn: sqlite3.Connection, digest: str, now: int) -> sqlite3.Row:
    row = conn.execute(
        "SELECT invitations.* FROM invitations JOIN users "
        "ON users.id=invitations.created_by "
        "WHERE token_hash=? AND expires_at>? "
        "AND revoked_at IS NULL AND redeemed_at IS NULL "
        "AND users.active=1 AND users.role='admin' AND users.must_change=0",
        (digest, now),
    ).fetchone()
    if not row or not _available(conn, row["username"], row["work_email"]):
        raise _invalid()
    return row


def redeem(store: AuthStore, code: str, password: str, address: str) -> dict:
    from api.auth.store import _HASH_SLOTS

    digest = token_digest(code)
    # The address limit also covers random guesses; no password hash until a
    # live code is found. Invalid tokens share a bounded account scope.
    store._reserve_attempt("invite:" + (digest or "invalid"), address)
    if digest is None:
        raise _invalid()
    validate_password(password)
    with store.connection() as conn:
        row = _usable(conn, digest, store.now())
        check_password_policy(row["work_email"], store.settings)
    if not _HASH_SLOTS.acquire(blocking=False):
        raise AuthError(
            429, "login_busy", "Authentication is busy. Try again shortly.", 2
        )
    try:
        encoded = hash_password(password)
        with store.connection(write=True) as conn:
            row = _usable(conn, digest, store.now())
            check_password_policy(row["work_email"], store.settings)
            user = store._insert(
                conn, row["username"], row["display_name"], row["role"], encoded, False
            )
            advanced.assign_email(conn, user.id, row["work_email"])
            conn.execute(
                "UPDATE invitations SET redeemed_at=? WHERE id=?",
                (store.now(), row["id"]),
            )
            # Registration intentionally creates no session: ordinary login follows.
            return {"username": user.username, "work_email": row["work_email"]}
    finally:
        _HASH_SLOTS.release()


def revoke_issued(conn: sqlite3.Connection, actor: str, now: int) -> None:
    conn.execute(
        "UPDATE invitations SET revoked_at=? WHERE created_by=? "
        "AND revoked_at IS NULL AND redeemed_at IS NULL",
        (now, actor),
    )
