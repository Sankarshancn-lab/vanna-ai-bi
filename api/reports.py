"""Owner-scoped, durable report definitions; never store credentials or SQL results."""

import os
import sqlite3
import time
import uuid
from calendar import monthrange
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import date
from pathlib import Path
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Response
from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from api.auth.routes import Store, require_workspace_mutation, require_workspace_user
from api.auth.security import AuthError
from api.auth.store import Session
from api.explorer import ExplorerQuery, Scope
from api.dataset_scope import ensure_dataset

router = APIRouter(prefix="/api/v1/reports", tags=["Reports"])
MAX_REPORTS = 100


class OverviewQuery(Scope):
    month: str = Field(default="", max_length=7)
    year_compare: bool = False

    @model_validator(mode="after")
    def validate_drill(self):
        if self.year_compare and (
            self.start_date != date(2017, 1, 1)
            or not self.end_date
            or (self.end_date.year, self.end_date.month) != (2017, 12)
        ):
            raise ValueError("Invalid calendar comparison scope.")
        if self.month:
            try:
                start = date.fromisoformat(self.month + "-01")
                end = start.replace(day=monthrange(start.year, start.month)[1])
            except ValueError as exc:
                raise ValueError("Invalid report month.") from exc
            if (self.start_date and end < self.start_date) or (
                self.end_date and start > self.end_date
            ):
                raise ValueError("Report month is outside selected dates.")
        return self


class OverviewDefinition(BaseModel):
    model_config = ConfigDict(extra="forbid")
    kind: Literal["overview"]
    query: OverviewQuery


class ExplorerDefinition(BaseModel):
    model_config = ConfigDict(extra="forbid")
    kind: Literal["explorer"]
    query: ExplorerQuery


Definition = Annotated[
    OverviewDefinition | ExplorerDefinition, Field(discriminator="kind")
]


class NameRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: str = Field(min_length=1, max_length=100, strict=True)

    @field_validator("name")
    @classmethod
    def valid_name(cls, value: str) -> str:
        value = value.strip()
        if not value or not value.isprintable():
            raise ValueError("Enter a valid report name.")
        return value


class CreateReport(NameRequest):
    definition: Definition


class SavedReport(BaseModel):
    id: str
    name: str
    definition: Definition
    created_at: int
    updated_at: int


class ReportStore:
    def __init__(self, identity_path: Path):
        self.identity_path = identity_path
        self.path = identity_path.with_name(identity_path.stem + ".reports.sqlite3")
        self.path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        if self.path.is_symlink() or self.path.resolve() == identity_path.resolve():
            raise AuthError(
                503, "report_storage_unavailable", "Invalid report storage path."
            )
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
                conn.execute("CREATE TABLE report_meta (version INTEGER NOT NULL)")
                conn.execute("INSERT INTO report_meta VALUES (1)")
                conn.execute("""
                    CREATE TABLE reports (
                      id TEXT PRIMARY KEY, owner_id TEXT NOT NULL,
                      name TEXT NOT NULL COLLATE NOCASE, definition TEXT NOT NULL,
                      created_at INTEGER NOT NULL, updated_at INTEGER NOT NULL,
                      UNIQUE(owner_id, name)
                    )
                """)
            elif tables != {"report_meta", "reports"} or list(
                row[0] for row in conn.execute("SELECT version FROM report_meta")
            ) != [1]:
                raise AuthError(
                    503,
                    "report_storage_unavailable",
                    "Report storage format is invalid.",
                )
        if new and os.name != "nt":
            self.path.chmod(0o600)

    @contextmanager
    def connection(self, *, write: bool = False) -> Iterator[sqlite3.Connection]:
        conn = sqlite3.connect(self.path, timeout=5)
        conn.row_factory = sqlite3.Row
        try:
            if write:
                conn.execute("BEGIN IMMEDIATE")
            yield conn
            if write:
                conn.commit()
        except BaseException:
            conn.rollback()
            raise
        finally:
            conn.close()

    @staticmethod
    def _report(row: sqlite3.Row) -> SavedReport:
        from pydantic import TypeAdapter

        return SavedReport(
            id=row["id"],
            name=row["name"],
            definition=TypeAdapter(Definition).validate_json(row["definition"]),
            created_at=row["created_at"],
            updated_at=row["updated_at"],
        )

    @classmethod
    def _find(cls, conn: sqlite3.Connection, owner: str, report_id: str) -> SavedReport:
        row = conn.execute(
            "SELECT * FROM reports WHERE owner_id=? AND id=?", (owner, report_id)
        ).fetchone()
        if row is None:
            raise AuthError(404, "report_not_found", "Report not found.")
        return cls._report(row)

    def list(self, owner: str) -> list[SavedReport]:
        with self.connection() as conn:
            return [
                self._report(row)
                for row in conn.execute(
                    "SELECT * FROM reports WHERE owner_id=? "
                    "ORDER BY updated_at DESC, id",
                    (owner,),
                )
            ]

    def create(self, owner: str, payload: CreateReport) -> SavedReport:
        ensure_dataset(self.identity_path, payload.definition.query.dataset_id)
        report_id = str(uuid.uuid4())
        timestamp = int(time.time())
        with self.connection(write=True) as conn:
            count = conn.execute(
                "SELECT COUNT(*) FROM reports WHERE owner_id=?", (owner,)
            ).fetchone()[0]
            if count >= MAX_REPORTS:
                raise AuthError(
                    409, "report_limit", "Delete a report before saving another."
                )
            if conn.execute(
                "SELECT 1 FROM reports WHERE owner_id=? AND name=?",
                (owner, payload.name),
            ).fetchone():
                raise AuthError(
                    409, "report_exists", "A report with that name already exists."
                )
            conn.execute(
                "INSERT INTO reports VALUES (?,?,?,?,?,?)",
                (
                    report_id,
                    owner,
                    payload.name,
                    payload.definition.model_dump_json(),
                    timestamp,
                    timestamp,
                ),
            )
            return self._find(conn, owner, report_id)

    def rename(self, owner: str, report_id: str, name: str) -> SavedReport:
        with self.connection(write=True) as conn:
            self._find(conn, owner, report_id)
            if conn.execute(
                "SELECT 1 FROM reports WHERE owner_id=? AND name=? AND id<>?",
                (owner, name, report_id),
            ).fetchone():
                raise AuthError(
                    409, "report_exists", "A report with that name already exists."
                )
            conn.execute(
                "UPDATE reports SET name=?, updated_at=? WHERE owner_id=? AND id=?",
                (name, int(time.time()), owner, report_id),
            )
            return self._find(conn, owner, report_id)

    def delete(self, owner: str, report_id: str) -> None:
        with self.connection(write=True) as conn:
            self._find(conn, owner, report_id)
            conn.execute(
                "DELETE FROM reports WHERE owner_id=? AND id=?", (owner, report_id)
            )


def get_report_store(store: Store) -> ReportStore:
    try:
        return ReportStore(store.path)
    except (sqlite3.Error, OSError, ValueError) as exc:
        raise AuthError(
            503, "report_storage_unavailable", "Report storage unavailable."
        ) from exc


Reports = Annotated[ReportStore, Depends(get_report_store)]
Reader = Annotated[Session, Depends(require_workspace_user)]
Writer = Annotated[Session, Depends(require_workspace_mutation)]


@router.get("", response_model=list[SavedReport])
def list_reports(session: Reader, store: Reports):
    return store.list(session.user.id)


@router.post("", status_code=201, response_model=SavedReport)
def create_report(payload: CreateReport, session: Writer, store: Reports):
    return store.create(session.user.id, payload)


@router.patch("/{report_id}", response_model=SavedReport)
def rename_report(
    report_id: str, payload: NameRequest, session: Writer, store: Reports
):
    return store.rename(session.user.id, report_id, payload.name)


@router.delete("/{report_id}", status_code=204)
def delete_report(report_id: str, session: Writer, store: Reports):
    store.delete(session.user.id, report_id)
    return Response(status_code=204)
