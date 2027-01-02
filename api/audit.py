"""Bounded, local HTTP security audit journal; never record request contents."""

from __future__ import annotations

import os
import sqlite3
import time
import uuid
from contextlib import closing
from pathlib import Path

# Match framework route templates, never the untrusted URL or query string.
ACTIONS = {
    ("POST", "/api/v1/auth/login"): "auth.login",
    ("POST", "/api/v1/auth/logout"): "auth.logout",
    ("POST", "/api/v1/auth/password"): "auth.password_change",
    ("POST", "/api/v1/auth/discover"): "auth.domain_discovery",
    ("POST", "/api/v1/auth/mfa/verify"): "mfa.verify",
    ("POST", "/api/v1/auth/mfa/enroll"): "mfa.enroll",
    ("POST", "/api/v1/auth/mfa/confirm"): "mfa.confirm",
    ("POST", "/api/v1/auth/mfa/disable"): "mfa.disable",
    ("POST", "/api/v1/auth/mfa/revoke-devices"): "mfa.revoke_devices",
    ("GET", "/api/v1/auth/users"): "admin.users_read",
    ("POST", "/api/v1/auth/users"): "admin.user_create",
    ("PATCH", "/api/v1/auth/users/{user_id}"): "admin.user_update",
    ("POST", "/api/v1/auth/users/{user_id}/password"): "admin.password_reset",
    ("PUT", "/api/v1/auth/users/{user_id}/email"): "admin.email_update",
    ("GET", "/api/v1/auth/invitations"): "admin.invites_read",
    ("POST", "/api/v1/auth/invitations"): "admin.invite_create",
    ("POST", "/api/v1/auth/invitations/{identifier}/revoke"): "admin.invite_revoke",
    ("POST", "/api/v1/auth/register"): "auth.register",
    ("GET", "/api/v1/auth/audit"): "admin.audit_read",
    ("POST", "/api/v1/analyst/query"): "analyst.query",
    ("GET", "/api/v1/reports"): "report.list",
    ("POST", "/api/v1/reports"): "report.create",
    ("PATCH", "/api/v1/reports/{report_id}"): "report.rename",
    ("DELETE", "/api/v1/reports/{report_id}"): "report.delete",
    ("GET", "/api/v1/analytics/overview"): "analytics.overview",
    ("GET", "/api/v1/analytics/explorer"): "analytics.explorer",
    ("GET", "/api/v1/analytics/predictive"): "analytics.predictive",
    ("GET", "/api/v1/analytics/dataset"): "analytics.dataset",
    ("GET", "/api/v1/analytics/datasets"): "analytics.dataset_library",
    ("GET", "/api/v1/analytics/datasets/{dataset_id}"): "analytics.dataset_preview",
    ("POST", "/api/v1/analytics/datasets"): "admin.dataset_import",
    ("POST", "/api/v1/analytics/datasets/inspect"): "admin.dataset_inspect",
    ("POST", "/api/v1/analytics/datasets/mapped"): "admin.dataset_mapped_import",
}
EVENTS = frozenset(ACTIONS.values())
MAX_EVENTS = 100_000
RETENTION_SECONDS = 90 * 24 * 60 * 60


def validated_uuid(value: str | None) -> str | None:
    """Accept only canonical, server-issued UUID format; never arbitrary text."""
    try:
        normalized = str(uuid.UUID(value)) if isinstance(value, str) else None
        return value if normalized == value else None
    except ValueError:
        return None


def outcome_for(status: int) -> str:
    if status == 202:
        return "pending"
    if 200 <= status < 300:
        return "success"
    if status == 429:
        return "throttled"
    if status in (401, 403):
        return "denied"
    if 400 <= status < 500:
        return "rejected"
    return "error"


class AuditStore:
    """Separate journal associated with one identity store; no migration needed."""

    def __init__(self, identity_path: Path):
        self.path = identity_path.with_name(identity_path.stem + ".audit.sqlite3")
        if self.path.is_symlink() or self.path.resolve() == identity_path.resolve():
            raise ValueError("Unsafe audit database path.")
        if self.path.exists() and os.path.samefile(self.path, identity_path):
            raise ValueError("Unsafe audit database alias.")
        # The identity directory is already provisioned by AuthStore.
        # Create with restricted mode before SQLite opens it.
        try:
            fd = os.open(self.path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
            os.close(fd)
        except FileExistsError:
            pass

    def _open(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.path.as_uri() + "?mode=rw", uri=True, timeout=2)
        conn.row_factory = sqlite3.Row
        try:
            conn.execute("BEGIN IMMEDIATE")
            tables = {
                row[0]
                for row in conn.execute(
                    "SELECT name FROM sqlite_master WHERE type='table' "
                    "AND name NOT LIKE 'sqlite_%'"
                )
            }
            if not tables:
                conn.execute("CREATE TABLE audit_meta (version INTEGER NOT NULL)")
                conn.execute("INSERT INTO audit_meta VALUES (1)")
                conn.execute("""
                    CREATE TABLE audit_events (
                        id INTEGER PRIMARY KEY AUTOINCREMENT,
                        occurred_at INTEGER NOT NULL,
                        request_id TEXT NOT NULL UNIQUE,
                        event TEXT NOT NULL,
                        actor_id TEXT,
                        status INTEGER NOT NULL CHECK(status BETWEEN 100 AND 599),
                        outcome TEXT NOT NULL,
                        duration_ms INTEGER NOT NULL CHECK(duration_ms>=0)
                    )
                    """)
                conn.execute("CREATE INDEX audit_time_idx ON audit_events(occurred_at)")
                conn.execute("CREATE INDEX audit_event_idx ON audit_events(event,id)")
            elif tables != {"audit_meta", "audit_events"} or [
                r[0] for r in conn.execute("SELECT version FROM audit_meta")
            ] != [1]:
                raise ValueError("Unsupported audit database schema.")
            return conn
        except BaseException:
            conn.close()
            raise

    def record(
        self,
        event: str,
        request_id: str,
        actor_id: str | None,
        status: int,
        duration_ms: int,
    ) -> None:
        if event not in EVENTS or validated_uuid(request_id) is None:
            raise ValueError("Invalid audit metadata.")
        if not 100 <= status <= 599 or not 0 <= duration_ms <= 86_400_000:
            raise ValueError("Invalid audit response metadata.")
        now = int(time.time())
        with closing(self._open()) as conn, conn:
            result = conn.execute(
                "INSERT INTO audit_events "
                "(occurred_at,request_id,event,actor_id,status,outcome,duration_ms) "
                "VALUES (?,?,?,?,?,?,?)",
                (
                    now,
                    request_id,
                    event,
                    validated_uuid(actor_id),
                    status,
                    outcome_for(status),
                    duration_ms,
                ),
            )
            conn.execute(
                "DELETE FROM audit_events WHERE occurred_at<?",
                (now - RETENTION_SECONDS,),
            )
            conn.execute(
                "DELETE FROM audit_events WHERE id<=?",
                (result.lastrowid - MAX_EVENTS,),
            )

    def read(
        self, limit: int, before: int | None = None, event: str | None = None
    ) -> dict:
        if not 1 <= limit <= 100 or (before is not None and before < 1):
            raise ValueError("Invalid audit page.")
        if event is not None and event not in EVENTS:
            raise ValueError("Unknown audit event.")
        predicates = ["occurred_at>=?"]
        params: list[int | str] = [int(time.time()) - RETENTION_SECONDS]
        if before is not None:
            predicates.append("id<?")
            params.append(before)
        if event:
            predicates.append("event=?")
            params.append(event)
        params.append(limit + 1)
        # All SQL fragments above are static, with values parameterized.
        with closing(self._open()) as conn, conn:
            rows = conn.execute(
                "SELECT id,occurred_at,request_id,event,actor_id,status,outcome,"
                "duration_ms FROM audit_events WHERE "
                + " AND ".join(predicates)
                + " ORDER BY id DESC LIMIT ?",
                params,
            ).fetchall()
        return {
            "items": [dict(row) for row in rows[:limit]],
            "next_before": rows[limit - 1]["id"] if len(rows) > limit else None,
            "retention_days": RETENTION_SECONDS // 86400,
            "max_events": MAX_EVENTS,
        }
