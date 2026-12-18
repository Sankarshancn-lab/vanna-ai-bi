"""Exercise SQL policy and read-only enforcement on an isolated database."""

import sqlite3
from contextlib import closing
from pathlib import Path

import pytest

from src import sql_security
from src.sql_security import SQLExecutionError, SQLSecurityError, execute_readonly


@pytest.fixture
def fixture_db(tmp_path: Path) -> Path:
    """Build a small test database without using the real Superstore data."""
    path = tmp_path / "sales.db"
    with closing(sqlite3.connect(path)) as db:
        db.execute(
            "CREATE TABLE order_items (row_id INTEGER PRIMARY KEY, "
            "category TEXT, sales REAL, profit REAL, order_date TEXT)"
        )
        db.executemany(
            "INSERT INTO order_items VALUES (?, ?, ?, ?, ?)",
            [
                (1, "Technology", 100, 20, "2017-01-01"),
                (2, "Furniture", 200, -10, "2017-02-01"),
                (3, "Technology", 50, 5, "2016-02-01"),
            ],
        )
        db.execute("CREATE TABLE private_data (secret TEXT)")
        db.execute("INSERT INTO private_data VALUES ('test')")
        db.commit()
    return path


@pytest.mark.parametrize(
    ("sql", "expected"),
    [
        ("SELECT SUM(sales) FROM order_items", 350.0),
        ("SELECT COUNT(*) FROM order_items", 3),
        ("SELECT COUNT(DISTINCT category) FROM main.order_items", 2),
        (
            "SELECT SUM(profit) FROM order_items WHERE category = 'Technology' "
            "AND strftime('%Y', order_date) = '2017'",
            20.0,
        ),
        (
            "WITH revenue AS (SELECT SUM(sales) AS total FROM order_items) "
            "SELECT total FROM revenue",
            350.0,
        ),
        ("SELECT COUNT(*) FROM order_items WHERE category = 'a;b'", 0),
        ("SELECT COUNT(*) FROM order_items;", 3),
    ],
)
def test_valid_sql(fixture_db: Path, sql: str, expected: float) -> None:
    result = execute_readonly(sql, fixture_db)
    assert result.rows == ((expected,),)
    assert not result.truncated


@pytest.mark.parametrize(
    "sql",
    [
        "",
        "DELETE FROM order_items",
        "UPDATE order_items SET sales = 0",
        "DROP TABLE order_items",
        "INSERT INTO order_items VALUES (1, 'x', 0, 0, '2017-01-01')",
        "SELECT * FROM order_items; DELETE FROM order_items",
        "PRAGMA table_info(order_items)",
        "ATTACH DATABASE 'other.db' AS other",
        "SELECT * FROM sqlite_schema",
        "SELECT * FROM private_data",
        "SELECT * FROM temp.order_items",
        "SELECT * FROM order_items JOIN private_data",
        "SELECT * FROM pragma_table_info('order_items')",
        "SELECT 1",
        "WITH RECURSIVE x(a) AS (SELECT 1 UNION ALL SELECT a+1 FROM x) "
        "SELECT * FROM order_items JOIN x",
        "SELECT * FROM order_items\x00",
        "SELECT " + (" " * 10_001) + "* FROM order_items",
    ],
)
def test_rejected_sql(fixture_db: Path, sql: str) -> None:
    with pytest.raises(SQLSecurityError):
        execute_readonly(sql, fixture_db)


@pytest.mark.parametrize(
    "sql",
    [
        "SELECT load_extension('anything') FROM order_items",
        "SELECT randomblob(1000000000) FROM order_items",
        "SELECT nonexistent_column FROM order_items",
    ],
)
def test_execution_policy(fixture_db: Path, sql: str) -> None:
    with pytest.raises((SQLExecutionError, SQLSecurityError)):
        execute_readonly(sql, fixture_db)


def test_result_limit(fixture_db: Path) -> None:
    result = execute_readonly("SELECT row_id FROM order_items", fixture_db, max_rows=2)
    assert len(result.rows) == 2
    assert result.truncated


def test_invalid_limit(fixture_db: Path) -> None:
    with pytest.raises(ValueError):
        execute_readonly("SELECT * FROM order_items", fixture_db, max_rows=0)


def test_missing_database(tmp_path: Path) -> None:
    path = tmp_path / "missing.db"
    with pytest.raises(SQLExecutionError):
        execute_readonly("SELECT * FROM order_items", path)
    assert not path.exists()


def test_database_unchanged(fixture_db: Path) -> None:
    original = fixture_db.read_bytes()
    with pytest.raises(SQLSecurityError):
        execute_readonly("DROP TABLE order_items", fixture_db)
    execute_readonly("SELECT AVG(sales) FROM order_items", fixture_db)
    assert fixture_db.read_bytes() == original


def test_authorizer_directly(fixture_db: Path) -> None:
    """Prove the SQLite layer denies operations even without the AST check."""
    with closing(sql_security._open_readonly(fixture_db)) as db:
        assert db.execute("SELECT COUNT(*) FROM order_items").fetchone() == (3,)
        for sql in (
            "DELETE FROM order_items",
            "SELECT secret FROM private_data",
            "PRAGMA table_info(order_items)",
            "SELECT load_extension('anything') FROM order_items",
        ):
            with pytest.raises(sqlite3.DatabaseError):
                db.execute(sql)


def test_query_timeout(fixture_db: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(sql_security, "QUERY_TIMEOUT_SECONDS", 0.0)
    query = "SELECT COUNT(*) FROM " + " CROSS JOIN ".join(
        f"order_items AS t{i}" for i in range(10)
    )
    with pytest.raises(SQLExecutionError, match="interrupted"):
        execute_readonly(query, fixture_db)
