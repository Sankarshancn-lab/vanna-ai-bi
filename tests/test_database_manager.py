"""Automated tests for SQLite database engineering."""

import sqlite3
from pathlib import Path

import pandas as pd
import pytest

from config.settings import PROCESSED_COLUMNS
from src.data_ingestion import load_dataset
from src.data_preprocessing import (
    calculate_reconciliation_metrics,
    preprocess_dataset,
)
from src.database_manager import (
    EXPECTED_INDEXES,
    DatabaseError,
    build_database,
    fetch_database_metrics,
    readonly_connection,
    verify_database,
)


@pytest.fixture(scope="module")
def processed_data() -> pd.DataFrame:
    """Prepare validated business records."""
    return preprocess_dataset(load_dataset())


@pytest.fixture(scope="module")
def database_path(
    processed_data: pd.DataFrame,
    tmp_path_factory: pytest.TempPathFactory,
) -> Path:
    """Create an isolated test database."""
    path = tmp_path_factory.mktemp("database") / "test.db"

    build_database(processed_data, path)

    return path


def test_database_created(database_path: Path) -> None:
    """Verify the database artifact exists."""
    assert database_path.is_file()
    assert database_path.stat().st_size > 0


def test_database_integrity(database_path: Path) -> None:
    """Verify SQLite structural integrity."""
    with readonly_connection(database_path) as connection:
        result = connection.execute("PRAGMA integrity_check").fetchone()

    assert result[0] == "ok"


def test_database_schema(database_path: Path) -> None:
    """Verify all expected columns are present."""
    with readonly_connection(database_path) as connection:
        rows = connection.execute("PRAGMA table_info(order_items)").fetchall()

    assert tuple(row["name"] for row in rows) == PROCESSED_COLUMNS


def test_primary_key(database_path: Path) -> None:
    """Verify row_id is the database primary key."""
    with readonly_connection(database_path) as connection:
        rows = connection.execute("PRAGMA table_info(order_items)").fetchall()

    assert [row["name"] for row in rows if row["pk"] > 0] == ["row_id"]


def test_required_indexes(database_path: Path) -> None:
    """Verify required business indexes exist."""
    with readonly_connection(database_path) as connection:
        rows = connection.execute("PRAGMA index_list(order_items)").fetchall()

    indexes = {row["name"] for row in rows}

    assert EXPECTED_INDEXES.issubset(indexes)


def test_record_count(
    database_path: Path,
    processed_data: pd.DataFrame,
) -> None:
    """Verify every processed record was inserted."""
    with readonly_connection(database_path) as connection:
        result = connection.execute("SELECT COUNT(*) FROM order_items").fetchone()

    assert result[0] == len(processed_data)


@pytest.mark.parametrize(
    "metric",
    [
        "records",
        "columns",
        "unique_row_ids",
        "unique_orders",
        "unique_customers",
        "unique_products",
        "total_quantity",
        "total_revenue",
        "total_profit",
        "profit_margin_percentage",
        "average_order_value",
        "average_discount_percentage",
        "loss_making_records",
        "total_negative_profit",
    ],
)
def test_business_metric_reconciliation(
    database_path: Path,
    processed_data: pd.DataFrame,
    metric: str,
) -> None:
    """Compare independently calculated SQL and pandas metrics."""
    expected = calculate_reconciliation_metrics(processed_data)

    with readonly_connection(database_path) as connection:
        actual = fetch_database_metrics(connection)

    if isinstance(expected[metric], int):
        assert actual[metric] == expected[metric]
    else:
        assert actual[metric] == pytest.approx(
            expected[metric],
            rel=0,
            abs=1e-8,
        )


def test_complete_database_verification(
    database_path: Path,
    processed_data: pd.DataFrame,
) -> None:
    """Verify the complete database audit."""
    report = verify_database(
        processed_data,
        database_path,
    )

    assert report["database_status"] == "PASS"
    assert report["record_level_integrity"] == "PASS"
    assert report["reconciliation"]["failed_checks"] == 0


@pytest.mark.parametrize(
    "statement",
    [
        "DELETE FROM order_items",
        "DROP TABLE order_items",
        "UPDATE order_items SET sales = 0",
        "CREATE TABLE unauthorized (id INTEGER)",
        "INSERT INTO order_items (row_id) VALUES (999999)",
    ],
)
def test_readonly_connection_blocks_writes(
    database_path: Path,
    statement: str,
) -> None:
    """Verify read-only connections reject database modifications."""
    with (
        readonly_connection(database_path) as connection,
        pytest.raises(sqlite3.OperationalError),
    ):
        connection.execute(statement)


def test_missing_database(tmp_path: Path) -> None:
    """Reject connections to nonexistent database files."""
    with (
        pytest.raises(DatabaseError),
        readonly_connection(tmp_path / "missing.db"),
    ):
        pass


def test_empty_dataset(
    processed_data: pd.DataFrame,
    tmp_path: Path,
) -> None:
    """Reject empty database input."""
    with pytest.raises(DatabaseError, match="empty"):
        build_database(
            processed_data.iloc[:0],
            tmp_path / "empty.db",
        )


def test_invalid_schema(
    processed_data: pd.DataFrame,
    tmp_path: Path,
) -> None:
    """Reject input with missing columns."""
    invalid = processed_data.drop(columns=["sales"])

    with pytest.raises(DatabaseError, match="schema"):
        build_database(
            invalid,
            tmp_path / "invalid.db",
        )


def test_duplicate_primary_keys(
    processed_data: pd.DataFrame,
    tmp_path: Path,
) -> None:
    """Reject duplicate row identifiers."""
    invalid = pd.concat(
        [processed_data, processed_data.iloc[:1]],
        ignore_index=True,
    )

    with pytest.raises(DatabaseError, match="duplicate"):
        build_database(
            invalid,
            tmp_path / "duplicate.db",
        )


def test_missing_values(
    processed_data: pd.DataFrame,
    tmp_path: Path,
) -> None:
    """Reject missing business values."""
    invalid = processed_data.copy()
    invalid.loc[invalid.index[0], "sales"] = float("nan")

    with pytest.raises(DatabaseError, match="missing"):
        build_database(
            invalid,
            tmp_path / "missing_values.db",
        )


@pytest.mark.parametrize(
    ("column", "value"),
    [
        ("sales", -100.0),
        ("quantity", 0),
        ("discount", 1.5),
        ("customer_id", ""),
        ("order_date", "2017-02-30"),
        ("ship_date", "2000-01-01"),
    ],
)
def test_database_constraints(
    processed_data: pd.DataFrame,
    tmp_path: Path,
    column: str,
    value: str | int | float,
) -> None:
    """Verify database constraints reject invalid records."""
    invalid = processed_data.copy()
    invalid.loc[invalid.index[0], column] = value

    with pytest.raises(DatabaseError):
        build_database(
            invalid,
            tmp_path / "constraint.db",
        )


def test_failed_build_preserves_existing_database(
    processed_data: pd.DataFrame,
    tmp_path: Path,
) -> None:
    """Ensure failed rebuilds preserve the previous valid database."""
    path = tmp_path / "preserved.db"

    build_database(processed_data, path)

    original_bytes = path.read_bytes()

    invalid = processed_data.copy()
    invalid.loc[invalid.index[0], "sales"] = -100.0

    with pytest.raises(DatabaseError):
        build_database(invalid, path)

    assert path.read_bytes() == original_bytes


def test_postal_codes_preserved(
    database_path: Path,
    processed_data: pd.DataFrame,
) -> None:
    """Verify postal codes remain text and retain source values."""
    with readonly_connection(database_path) as connection:
        result = connection.execute(
            """
            SELECT postal_code, typeof(postal_code)
            FROM order_items
            ORDER BY row_id
            """
        ).fetchall()

    expected = processed_data.sort_values("row_id")["postal_code"].tolist()

    assert [row[0] for row in result] == expected
    assert all(row[1] == "text" for row in result)


def test_record_level_changes_detected(
    database_path: Path,
    processed_data: pd.DataFrame,
) -> None:
    """Detect changes even when aggregate KPIs remain unchanged."""
    invalid = processed_data.copy()

    invalid.loc[invalid.index[0], "product_name"] = "Modified product"

    with pytest.raises(
        DatabaseError,
        match="record-level",
    ):
        verify_database(invalid, database_path)
