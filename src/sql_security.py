"""Validate and execute untrusted SQLite analytics queries defensively."""

from __future__ import annotations

import logging
import sqlite3
from contextlib import closing
from dataclasses import dataclass
from pathlib import Path
from time import perf_counter

import sqlglot
from sqlglot import exp
from sqlglot.errors import SqlglotError

from config.settings import DATABASE_FILE, ORDER_ITEMS_TABLE, PROCESSED_COLUMNS

logger = logging.getLogger(__name__)
MAX_SQL_BYTES = 10_000
MAX_RESULT_ROWS = 1_000
QUERY_TIMEOUT_SECONDS = 5.0
ALLOWED_FUNCTIONS = frozenset(
    "abs avg ceil ceiling coalesce count date datetime dense_rank floor "
    "glob group_concat ifnull julianday lag lead length like lower ltrim "
    "max min nullif rank replace round row_number rtrim strftime substr "
    "substring sum time total trim unixepoch upper first_value last_value "
    "nth_value ntile percent_rank cume_dist".split()
)
ALLOWED_COLUMNS = frozenset(column.casefold() for column in PROCESSED_COLUMNS)
SQLiteValue = int | float | str | bytes | None


class SQLSecurityError(ValueError):
    """Raised when an untrusted query violates the SQL policy."""


class SQLExecutionError(RuntimeError):
    """Raised when a permitted query cannot complete safely."""


@dataclass(frozen=True)
class QueryResult:
    """Represent a bounded SQL result with explicit truncation metadata."""

    columns: tuple[str, ...]
    rows: tuple[tuple[SQLiteValue, ...], ...]
    truncated: bool
    elapsed_seconds: float


def validate_sql(sql: str) -> str:
    """Require one SQLite SELECT over the approved business table."""
    if not isinstance(sql, str) or not sql.strip():
        raise SQLSecurityError("SQL must be a nonempty string.")
    try:
        length = len(sql.encode("utf-8"))
    except UnicodeError as exc:
        raise SQLSecurityError("Invalid SQL text encoding.") from exc
    if length > MAX_SQL_BYTES or "\x00" in sql:
        raise SQLSecurityError("SQL contains invalid or excessive input.")
    try:
        statements = sqlglot.parse(sql, read="sqlite")
    except (SqlglotError, RecursionError) as exc:
        raise SQLSecurityError("SQL could not be parsed.") from exc
    if len(statements) != 1 or not isinstance(statements[0], exp.Select):
        raise SQLSecurityError("Exactly one SELECT statement is permitted.")

    statement = statements[0]
    if any(node.args.get("recursive") for node in statement.find_all(exp.With)):
        raise SQLSecurityError("Recursive queries are not permitted.")
    cte_names = {cte.alias_or_name.casefold() for cte in statement.find_all(exp.CTE)}
    approved = ORDER_ITEMS_TABLE.casefold()
    if approved in cte_names:
        raise SQLSecurityError("CTEs cannot shadow the approved business table.")
    has_business_table = False
    for table in statement.find_all(exp.Table):
        if not isinstance(table.this, exp.Identifier):
            raise SQLSecurityError("Table-valued functions are not permitted.")
        name = table.name.casefold()
        if table.catalog or (table.db and table.db.casefold() != "main"):
            raise SQLSecurityError("Only the main business database is permitted.")
        if name == approved:
            has_business_table = True
        elif name not in cte_names or table.db:
            raise SQLSecurityError(f"Unapproved table: {table.name}")
    if not has_business_table:
        raise SQLSecurityError("Query must reference the approved business table.")
    return sql.strip()


def _authorizer(
    action: int,
    arg1: str | None,
    arg2: str | None,
    database: str | None,
    source: str | None,
) -> int:
    """Deny every operation except approved reads and analytic functions."""
    if action == sqlite3.SQLITE_SELECT:
        return sqlite3.SQLITE_OK
    if action == sqlite3.SQLITE_READ:
        table = (arg1 or "").casefold()
        column = (arg2 or "").casefold()
        if (
            (database == "main" or (database is None and column == ""))
            and table == ORDER_ITEMS_TABLE.casefold()
            and (column == "" or column in ALLOWED_COLUMNS)
        ):
            return sqlite3.SQLITE_OK
    if action == sqlite3.SQLITE_FUNCTION:
        if (arg2 or "").casefold() in ALLOWED_FUNCTIONS:
            return sqlite3.SQLITE_OK
    return sqlite3.SQLITE_DENY


def _open_readonly(database_path: Path) -> sqlite3.Connection:
    """Open an existing database with defense-in-depth resource restrictions."""
    uri = database_path.resolve(strict=True).as_uri() + "?mode=ro"
    connection = sqlite3.connect(uri, uri=True, timeout=2.0, cached_statements=0)
    try:
        connection.execute("PRAGMA query_only = ON")
        connection.execute("PRAGMA trusted_schema = OFF")
        if connection.execute("PRAGMA query_only").fetchone() != (1,):
            raise SQLExecutionError("Could not enforce query-only mode.")
        connection.setlimit(sqlite3.SQLITE_LIMIT_LENGTH, 1_000_000)
        connection.setlimit(sqlite3.SQLITE_LIMIT_SQL_LENGTH, MAX_SQL_BYTES)
        connection.setlimit(sqlite3.SQLITE_LIMIT_EXPR_DEPTH, 100)
        connection.set_authorizer(_authorizer)
    except BaseException:
        connection.close()
        raise
    return connection


def execute_readonly(
    sql: str,
    database_path: Path = DATABASE_FILE,
    *,
    max_rows: int = MAX_RESULT_ROWS,
) -> QueryResult:
    """Validate SQL, enforce read-only access, and return bounded results."""
    if type(max_rows) is not int or not 1 <= max_rows <= MAX_RESULT_ROWS:
        raise ValueError(f"max_rows must be an integer from 1 to {MAX_RESULT_ROWS}.")
    statement = validate_sql(sql)
    started = perf_counter()
    deadline = started + QUERY_TIMEOUT_SECONDS
    try:
        with closing(_open_readonly(Path(database_path))) as connection:
            connection.set_progress_handler(
                lambda: int(perf_counter() >= deadline), 1_000
            )
            cursor = connection.execute(statement)
            if cursor.description is None:
                raise SQLSecurityError("Query did not produce a result set.")
            columns = tuple(column[0] for column in cursor.description)
            rows = cursor.fetchmany(max_rows + 1)
    except (OSError, sqlite3.Error) as exc:
        logger.warning("Read-only query rejected or failed: %s", exc)
        raise SQLExecutionError(f"Read-only query failed: {exc}") from exc
    return QueryResult(
        columns=columns,
        rows=tuple(rows[:max_rows]),
        truncated=len(rows) > max_rows,
        elapsed_seconds=perf_counter() - started,
    )
