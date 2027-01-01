"""Separate SQLite identity store. No business data or plaintext passwords."""

from __future__ import annotations

import hashlib
import os
import sqlite3
import time
import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from threading import BoundedSemaphore

from api.auth import advanced, invitations
from api.auth.enterprise import check_password_policy, normalize_email
from api.auth.security import (
    DUMMY_HASH,
    ROLES,
    AuthError,
    hash_password,
    new_token,
    normalize_username,
    token_digest,
    validate_username,
    verify_password,
)
from api.auth.settings import AuthSettings

_HASH_SLOTS = BoundedSemaphore(3)
_SCHEMA = (
    "CREATE TABLE auth_meta (version INTEGER NOT NULL)",
    "INSERT INTO auth_meta VALUES (1)",
    """CREATE TABLE users (
        id TEXT PRIMARY KEY, username TEXT NOT NULL UNIQUE,
        display_name TEXT NOT NULL, role TEXT NOT NULL
            CHECK(role IN ('admin','analyst','viewer')),
        password_hash TEXT NOT NULL, active INTEGER NOT NULL CHECK(active IN (0,1)),
        must_change INTEGER NOT NULL CHECK(must_change IN (0,1)),
        created_at INTEGER NOT NULL
    )""",
    """CREATE TABLE sessions (
        token_hash TEXT PRIMARY KEY, public_id TEXT NOT NULL UNIQUE,
        user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
        csrf TEXT NOT NULL, created_at INTEGER NOT NULL,
        expires_at INTEGER NOT NULL, last_seen INTEGER NOT NULL
    )""",
    "CREATE INDEX sessions_user_idx ON sessions (user_id)",
    """CREATE TABLE login_attempts (
        scope TEXT PRIMARY KEY, window_start INTEGER NOT NULL, attempts INTEGER NOT NULL
    )""",
)


@dataclass(frozen=True)
class User:
    id: str
    username: str
    display_name: str
    role: str
    active: bool
    must_change_password: bool
    created_at: int
    work_email: str | None = None


@dataclass(frozen=True)
class Session:
    user: User
    public_id: str
    token_hash: str
    csrf_token: str
    expires_at: int
    idle_expires_at: int


def _user(row: sqlite3.Row) -> User:
    return User(
        row["id"],
        row["username"],
        row["display_name"],
        row["role"],
        bool(row["active"]),
        bool(row["must_change"]),
        row["created_at"],
        row["work_email"],
    )


def _display_name(value: str) -> str:
    value = value.strip()
    if not 1 <= len(value) <= 80 or not value.isprintable():
        raise AuthError(422, "invalid_name", "Enter a display name of 1–80 characters.")
    return value


def _role(value: str) -> str:
    if value not in ROLES:
        raise AuthError(422, "invalid_role", "Choose Admin, Analyst or Viewer.")
    return value


class AuthStore:
    def __init__(self, settings: AuthSettings):
        self.settings = settings
        self.path = settings.database
        if self.path.name.lower() == "superstore.db":
            raise AuthError(
                503,
                "identity_unavailable",
                "Use a separate identity database, not Superstore.",
            )
        self.initialize()

    def now(self) -> int:
        return int(time.time())

    @contextmanager
    def connection(self, *, write: bool = False) -> Iterator[sqlite3.Connection]:
        connection = sqlite3.connect(self.path, timeout=5)
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys=ON")
        try:
            if write:
                connection.execute("BEGIN IMMEDIATE")
            yield connection
            if write:
                connection.commit()
        except BaseException:
            connection.rollback()
            raise
        finally:
            connection.close()

    def initialize(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        new = not self.path.exists()
        with self.connection(write=True) as conn:
            tables = {
                row[0]
                for row in conn.execute(
                    "SELECT name FROM sqlite_master WHERE type='table' "
                    "AND name NOT LIKE 'sqlite_%'"
                )
            }
            if not tables:
                for statement in _SCHEMA:
                    conn.execute(statement)
            base_tables = {"auth_meta", "users", "sessions", "login_attempts"}
            if not tables:
                tables = base_tables
            if "auth_meta" not in tables:
                raise AuthError(
                    503,
                    "identity_unavailable",
                    "Identity database format is not recognized.",
                )
            version = [row[0] for row in conn.execute("SELECT version FROM auth_meta")]
            if version == [1] and tables == base_tables:
                for statement in advanced.MIGRATION:
                    conn.execute(statement)
                conn.execute("UPDATE auth_meta SET version=2")
                version = [2]
                tables = base_tables | advanced.TABLES
            if version == [2] and tables == base_tables | advanced.TABLES:
                for statement in invitations.MIGRATION:
                    conn.execute(statement)
                conn.execute("UPDATE auth_meta SET version=3")
            elif (
                version != [3]
                or tables != base_tables | advanced.TABLES | invitations.TABLES
            ):
                raise AuthError(
                    503,
                    "identity_unavailable",
                    "Identity database format or version is not supported.",
                )
        if new and os.name != "nt":
            self.path.chmod(0o600)

    @staticmethod
    def _admin(conn: sqlite3.Connection, actor: str) -> None:
        row = conn.execute("SELECT * FROM users WHERE id=?", (actor,)).fetchone()
        if not row or not row["active"] or row["role"] != "admin" or row["must_change"]:
            raise AuthError(403, "forbidden", "Administrator access is required.")

    @staticmethod
    def _find(conn: sqlite3.Connection, user_id: str) -> sqlite3.Row:
        row = conn.execute("SELECT * FROM users WHERE id=?", (user_id,)).fetchone()
        if not row:
            raise AuthError(404, "user_not_found", "User not found.")
        return row

    def _insert(
        self,
        conn: sqlite3.Connection,
        username: str,
        display_name: str,
        role: str,
        encoded: str,
        must_change: bool,
    ) -> User:
        user_id = str(uuid.uuid4())
        if conn.execute("SELECT 1 FROM users WHERE username=?", (username,)).fetchone():
            raise AuthError(409, "username_exists", "That username is already in use.")
        conn.execute(
            "INSERT INTO users (id,username,display_name,role,password_hash,"
            "active,must_change,created_at) VALUES (?,?,?,?,?,?,?,?)",
            (
                user_id,
                username,
                display_name,
                role,
                encoded,
                1,
                int(must_change),
                self.now(),
            ),
        )
        return _user(self._find(conn, user_id))

    def bootstrap(self, username: str, display_name: str, password: str) -> User:
        """The interactive CLI is the only first-admin creation path."""
        username, display_name = (
            validate_username(username),
            _display_name(display_name),
        )
        encoded = hash_password(password)
        with self.connection(write=True) as conn:
            if conn.execute("SELECT 1 FROM users LIMIT 1").fetchone():
                raise AuthError(
                    409,
                    "already_initialized",
                    "An identity store already exists. Use an administrator account.",
                )
            return self._insert(conn, username, display_name, "admin", encoded, False)

    def create_user(
        self,
        actor: str,
        username: str,
        name: str,
        role: str,
        password: str,
        work_email: str | None = None,
    ) -> User:
        username, name, role = (
            validate_username(username),
            _display_name(name),
            _role(role),
        )
        encoded = hash_password(password)
        with self.connection(write=True) as conn:
            self._admin(conn, actor)
            user = self._insert(conn, username, name, role, encoded, True)
            if work_email:
                advanced.assign_email(conn, user.id, work_email)
            return _user(self._find(conn, user.id))

    def list_users(self, actor: str) -> list[User]:
        with self.connection() as conn:
            self._admin(conn, actor)
            return [
                _user(row)
                for row in conn.execute("SELECT * FROM users ORDER BY username")
            ]

    def update_user(self, actor: str, user_id: str, role: str, active: bool) -> User:
        role = _role(role)
        with self.connection(write=True) as conn:
            self._admin(conn, actor)
            row = self._find(conn, user_id)
            if actor == user_id and (not active or role != "admin"):
                raise AuthError(
                    409,
                    "self_admin_change",
                    "You cannot disable or demote your own administrator account.",
                )
            if (
                row["role"] == "admin"
                and row["active"]
                and (not active or role != "admin")
            ):
                remaining = conn.execute(
                    "SELECT COUNT(*) FROM users WHERE role='admin' "
                    "AND active=1 AND id<>?",
                    (user_id,),
                ).fetchone()[0]
                if not remaining:
                    raise AuthError(
                        409, "last_admin", "Keep at least one active administrator."
                    )
            if role != row["role"] or int(active) != row["active"]:
                conn.execute(
                    "UPDATE users SET role=?, active=? WHERE id=?",
                    (role, int(active), user_id),
                )
                invitations.revoke_issued(conn, user_id, self.now())
                advanced.revoke_security(conn, user_id)
                conn.execute("DELETE FROM sessions WHERE user_id=?", (user_id,))
            return _user(self._find(conn, user_id))

    def reset_password(self, actor: str, user_id: str, password: str) -> None:
        if actor == user_id:
            raise AuthError(
                409, "self_reset", "Use your profile to change your own password."
            )
        encoded = hash_password(password)
        with self.connection(write=True) as conn:
            self._admin(conn, actor)
            self._find(conn, user_id)
            conn.execute(
                "UPDATE users SET password_hash=?, must_change=1 WHERE id=?",
                (encoded, user_id),
            )
            invitations.revoke_issued(conn, user_id, self.now())
            advanced.revoke_security(conn, user_id)
            conn.execute("DELETE FROM sessions WHERE user_id=?", (user_id,))

    def _reserve_attempt(self, username: str, address: str) -> None:
        now = self.now()
        cutoff = now - self.settings.throttle_seconds
        # Store bounded keys and atomically reserve the attempt before hashing.
        scopes = (
            (
                "account:"
                + hashlib.sha256(username.encode("utf-8", "replace")).hexdigest(),
                self.settings.account_attempts,
            ),
            (
                "address:" + hashlib.sha256(address.encode()).hexdigest(),
                self.settings.address_attempts,
            ),
        )
        with self.connection(write=True) as conn:
            conn.execute("DELETE FROM login_attempts WHERE window_start<=?", (cutoff,))
            for scope, limit in scopes:
                existing = conn.execute(
                    "SELECT * FROM login_attempts WHERE scope=?", (scope,)
                ).fetchone()
                if existing and existing["attempts"] >= limit:
                    retry = max(
                        1,
                        existing["window_start"] + self.settings.throttle_seconds - now,
                    )
                    raise AuthError(
                        429,
                        "login_throttled",
                        "Too many login attempts. Try again shortly.",
                        retry,
                    )
            for scope, _ in scopes:
                conn.execute(
                    "INSERT INTO login_attempts VALUES (?,?,1) "
                    "ON CONFLICT(scope) DO UPDATE SET attempts=attempts+1",
                    (scope, now),
                )

    def issue_session(
        self, conn: sqlite3.Connection, fresh: sqlite3.Row, previous: str | None
    ) -> tuple[str, Session]:
        now = self.now()
        token, csrf, public_id = new_token(), new_token(), str(uuid.uuid4())
        digest = token_digest(token)
        assert digest is not None
        conn.execute(
            "DELETE FROM sessions WHERE expires_at<=? OR last_seen<=?",
            (now, now - self.settings.idle_seconds),
        )
        old_digest = token_digest(previous)
        if old_digest:
            conn.execute("DELETE FROM sessions WHERE token_hash=?", (old_digest,))
        expires = now + self.settings.absolute_seconds
        conn.execute(
            "DELETE FROM sessions WHERE user_id=? AND token_hash NOT IN "
            "(SELECT token_hash FROM sessions WHERE user_id=? "
            "ORDER BY created_at DESC, rowid DESC LIMIT 4)",
            (fresh["id"], fresh["id"]),
        )
        conn.execute(
            "INSERT INTO sessions VALUES (?,?,?,?,?,?,?)",
            (digest, public_id, fresh["id"], csrf, now, expires, now),
        )
        conn.execute(
            "DELETE FROM login_attempts WHERE scope=?",
            ("account:" + hashlib.sha256(fresh["username"].encode()).hexdigest(),),
        )
        return token, Session(
            _user(fresh),
            public_id,
            digest,
            csrf,
            expires,
            min(expires, now + self.settings.idle_seconds),
        )

    def login(
        self,
        username: str,
        password: str,
        address: str,
        previous: str | None = None,
        trusted: str | None = None,
    ) -> tuple[str, Session] | advanced.Challenge:
        normalized = normalize_username(username)
        is_email = "@" in normalized
        if is_email:
            normalized = normalize_email(normalized)
            check_password_policy(normalized, self.settings)
        elif self.settings.enterprise_only or self.settings.allowed_domains:
            raise AuthError(403, "work_email_required", "Use your assigned work email.")
        if not _HASH_SLOTS.acquire(blocking=False):
            raise AuthError(
                429, "login_busy", "Authentication is busy. Try again shortly.", 2
            )
        try:
            # Throttle both aliases against the same immutable account identifier.
            with self.connection() as conn:
                row = conn.execute(
                    "SELECT * FROM users WHERE work_email=?"
                    if is_email
                    else "SELECT * FROM users WHERE username=?",
                    (normalized,),
                ).fetchone()
            self._reserve_attempt(row["username"] if row else normalized, address)
            encoded = row["password_hash"] if row else DUMMY_HASH
            valid = verify_password(password, encoded)
            if not row or not row["active"] or not valid:
                raise AuthError(
                    401, "invalid_credentials", "Incorrect username or password."
                )
            with self.connection(write=True) as conn:
                fresh = self._find(conn, row["id"])
                if (
                    not fresh["active"]
                    or fresh["password_hash"] != encoded
                    or (is_email and fresh["work_email"] != normalized)
                ):
                    raise AuthError(
                        401, "invalid_credentials", "Incorrect username or password."
                    )
                check_password_policy(fresh["work_email"], self.settings)
                if advanced.needs_challenge(self, conn, fresh["id"], trusted):
                    return advanced.create_challenge(self, conn, fresh["id"], previous)
                return self.issue_session(conn, fresh, previous)
        finally:
            _HASH_SLOTS.release()

    def session(self, token: str | None, *, touch: bool = True) -> Session | None:
        digest = token_digest(token)
        if digest is None:
            return None
        now = self.now()
        with self.connection(write=touch) as conn:
            row = conn.execute(
                """SELECT users.*, sessions.public_id, sessions.token_hash,
                          sessions.csrf, sessions.expires_at, sessions.last_seen
                   FROM sessions JOIN users ON users.id=sessions.user_id
                   WHERE sessions.token_hash=?""",
                (digest,),
            ).fetchone()
            if (
                not row
                or not row["active"]
                or row["expires_at"] <= now
                or row["last_seen"] + self.settings.idle_seconds <= now
            ):
                return None
            try:
                check_password_policy(row["work_email"], self.settings)
            except AuthError:
                return None
            last_seen = row["last_seen"]
            if touch and now - last_seen >= 15:
                conn.execute(
                    "UPDATE sessions SET last_seen=? WHERE token_hash=?", (now, digest)
                )
                last_seen = now
            return Session(
                _user(row),
                row["public_id"],
                digest,
                row["csrf"],
                row["expires_at"],
                min(row["expires_at"], last_seen + self.settings.idle_seconds),
            )

    def logout(self, session: Session) -> None:
        with self.connection(write=True) as conn:
            conn.execute(
                "DELETE FROM sessions WHERE token_hash=?", (session.token_hash,)
            )

    def change_password(
        self, session: Session, old: str, new: str, address: str
    ) -> None:
        self._reserve_attempt(session.user.username, address)
        with self.connection() as conn:
            row = self._find(conn, session.user.id)
        if not row["active"] or not verify_password(old, row["password_hash"]):
            raise AuthError(
                422, "incorrect_password", "The current password is incorrect."
            )
        encoded = hash_password(new)
        if verify_password(new, row["password_hash"]):
            raise AuthError(422, "same_password", "Choose a different password.")
        with self.connection(write=True) as conn:
            fresh = self._find(conn, session.user.id)
            valid_session = conn.execute(
                "SELECT 1 FROM sessions WHERE token_hash=? "
                "AND expires_at>? AND last_seen>?",
                (
                    session.token_hash,
                    self.now(),
                    self.now() - self.settings.idle_seconds,
                ),
            ).fetchone()
            if (
                not fresh["active"]
                or fresh["password_hash"] != row["password_hash"]
                or not valid_session
            ):
                raise AuthError(401, "session_expired", "Sign in again.")
            conn.execute(
                "UPDATE users SET password_hash=?, must_change=0 WHERE id=?",
                (encoded, session.user.id),
            )
            invitations.revoke_issued(conn, session.user.id, self.now())
            advanced.revoke_security(conn, session.user.id)
            conn.execute("DELETE FROM sessions WHERE user_id=?", (session.user.id,))
