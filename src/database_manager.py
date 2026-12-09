"""Build and verify the Superstore SQLite business database."""

import logging
import os
import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from tempfile import NamedTemporaryFile
from typing import Any

import numpy as np
import pandas as pd

from config.settings import (
    DATABASE_DIR,
    DATABASE_FILE,
    ORDER_ITEMS_TABLE,
    PROCESSED_COLUMNS,
)
from src.data_preprocessing import (
    PROCESSED_DTYPES,
    calculate_reconciliation_metrics,
    load_processed_dataset,
)

logger = logging.getLogger(__name__)

SCHEMA_FILE = DATABASE_DIR / "schema.sql"

EXPECTED_INDEXES = {
    "idx_order_items_order_id",
    "idx_order_items_order_date",
    "idx_order_items_customer_id",
    "idx_order_items_product_id",
    "idx_order_items_region_segment",
    "idx_order_items_category_subcategory",
}

FINANCIAL_TOLERANCE = 1e-8


class DatabaseError(Exception):
    """Raised when database creation or verification fails."""


@contextmanager
def readonly_connection(
    database_path: Path = DATABASE_FILE,
) -> Iterator[sqlite3.Connection]:
    """Open an existing database using a read-only SQLite connection."""
    database_path = Path(database_path).resolve()

    if not database_path.is_file():
        raise DatabaseError(f"Database file does not exist: {database_path}")

    connection: sqlite3.Connection | None = None

    try:
        uri = f"{database_path.as_uri()}?mode=ro"

        connection = sqlite3.connect(
            uri,
            uri=True,
            timeout=10.0,
        )

        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA query_only = ON")

        yield connection

    finally:
        if connection is not None:
            connection.close()


def validate_database_input(dataframe: pd.DataFrame) -> None:
    """Validate the standardized dataset before database insertion."""
    if tuple(dataframe.columns) != PROCESSED_COLUMNS:
        raise DatabaseError("Invalid processed dataset schema.")

    if dataframe.empty:
        raise DatabaseError("Cannot build database from empty data.")

    if dataframe.isna().any().any():
        raise DatabaseError("Dataset contains missing values.")

    if dataframe["row_id"].duplicated().any():
        raise DatabaseError("Dataset contains duplicate row IDs.")

    numeric_columns = [
        "row_id",
        "sales",
        "quantity",
        "discount",
        "profit",
    ]

    try:
        numeric_values = dataframe[numeric_columns].to_numpy(dtype=float)
    except (TypeError, ValueError) as exc:
        raise DatabaseError("Invalid numerical values.") from exc

    if not np.isfinite(numeric_values).all():
        raise DatabaseError("Dataset contains non-finite values.")


def fetch_database_metrics(
    connection: sqlite3.Connection,
) -> dict[str, int | float]:
    """Calculate business KPIs directly using independent SQL."""
    query = """
        SELECT
            COUNT(*) AS records,
            COUNT(DISTINCT row_id) AS unique_row_ids,
            COUNT(DISTINCT order_id) AS unique_orders,
            COUNT(DISTINCT customer_id) AS unique_customers,
            COUNT(DISTINCT product_id) AS unique_products,
            SUM(quantity) AS total_quantity,
            SUM(sales) AS total_revenue,
            SUM(profit) AS total_profit,
            100.0 * SUM(profit) /
                NULLIF(SUM(sales), 0)
                AS profit_margin_percentage,
            SUM(sales) /
                NULLIF(COUNT(DISTINCT order_id), 0)
                AS average_order_value,
            AVG(discount) * 100.0
                AS average_discount_percentage,
            SUM(
                CASE WHEN profit < 0 THEN 1 ELSE 0 END
            ) AS loss_making_records,
            SUM(
                CASE WHEN profit < 0 THEN profit ELSE 0 END
            ) AS total_negative_profit
        FROM order_items
    """

    cursor = connection.execute(query)
    row = cursor.fetchone()

    if row is None or row[0] == 0:
        raise DatabaseError("Database contains no business records.")

    column_names = [description[0] for description in cursor.description]

    metrics = dict(zip(column_names, row, strict=True))

    schema = connection.execute("PRAGMA table_info(order_items)").fetchall()

    metrics["columns"] = len(schema)

    return metrics


def verify_database(
    dataframe: pd.DataFrame,
    database_path: Path = DATABASE_FILE,
) -> dict[str, Any]:
    """Verify schema, integrity, records and financial reconciliation."""
    validate_database_input(dataframe)

    with readonly_connection(database_path) as connection:
        integrity = [
            row[0] for row in connection.execute("PRAGMA integrity_check").fetchall()
        ]

        if integrity != ["ok"]:
            raise DatabaseError(f"SQLite integrity check failed: {integrity}")

        schema = connection.execute("PRAGMA table_info(order_items)").fetchall()

        actual_columns = tuple(row["name"] for row in schema)

        if actual_columns != PROCESSED_COLUMNS:
            raise DatabaseError("Database schema mismatch.")

        primary_keys = [row["name"] for row in schema if row["pk"] > 0]

        if primary_keys != ["row_id"]:
            raise DatabaseError("Incorrect database primary key.")

        indexes = {
            row["name"]
            for row in connection.execute("PRAGMA index_list(order_items)").fetchall()
        }

        if not EXPECTED_INDEXES.issubset(indexes):
            raise DatabaseError("Required database indexes are missing.")

        database_metrics = fetch_database_metrics(connection)

        database_data = pd.read_sql_query(
            "SELECT * FROM order_items ORDER BY row_id",
            connection,
        )

    expected_data = (
        dataframe.sort_values("row_id").reset_index(drop=True).astype(PROCESSED_DTYPES)
    )

    actual_data = database_data.reset_index(drop=True).astype(PROCESSED_DTYPES)

    try:
        pd.testing.assert_frame_equal(
            expected_data,
            actual_data,
            check_exact=True,
        )
    except AssertionError as exc:
        raise DatabaseError("Database record-level reconciliation failed.") from exc

    expected_metrics = calculate_reconciliation_metrics(dataframe)

    checks: list[dict[str, Any]] = []

    for metric, expected in expected_metrics.items():
        actual = database_metrics[metric]

        if isinstance(expected, int):
            passed = expected == actual
        else:
            passed = bool(
                np.isclose(
                    expected,
                    actual,
                    rtol=0,
                    atol=FINANCIAL_TOLERANCE,
                )
            )

        checks.append(
            {
                "metric": metric,
                "expected": expected,
                "actual": actual,
                "status": "PASS" if passed else "FAIL",
            }
        )

    failed = [check["metric"] for check in checks if check["status"] == "FAIL"]

    if failed:
        raise DatabaseError("Database KPI reconciliation failed: " + ", ".join(failed))

    return {
        "database_status": "PASS",
        "database_engine": "SQLite",
        "sqlite_version": sqlite3.sqlite_version,
        "table_name": ORDER_ITEMS_TABLE,
        "integrity_check": "PASS",
        "schema_check": "PASS",
        "primary_key_check": "PASS",
        "record_level_integrity": "PASS",
        "index_count": len(indexes),
        "indexes": sorted(indexes),
        "business_metrics": database_metrics,
        "reconciliation": {
            "status": "PASS",
            "total_checks": len(checks),
            "passed_checks": len(checks),
            "failed_checks": 0,
            "checks": checks,
        },
    }


def build_database(
    dataframe: pd.DataFrame,
    database_path: Path = DATABASE_FILE,
    schema_path: Path = SCHEMA_FILE,
) -> dict[str, Any]:
    """Build and verify a temporary database before publishing it."""
    validate_database_input(dataframe)

    database_path = Path(database_path)
    schema_path = Path(schema_path)

    if not schema_path.is_file():
        raise DatabaseError(f"Database schema file not found: {schema_path}")

    database_path.parent.mkdir(
        parents=True,
        exist_ok=True,
    )

    temporary_path: Path | None = None
    connection: sqlite3.Connection | None = None

    try:
        schema_sql = schema_path.read_text(encoding="utf-8")

        with NamedTemporaryFile(
            dir=database_path.parent,
            suffix=".db",
            delete=False,
        ) as temporary_file:
            temporary_path = Path(temporary_file.name)

        connection = sqlite3.connect(temporary_path)

        connection.execute("PRAGMA foreign_keys = ON")
        connection.execute("PRAGMA journal_mode = DELETE")

        connection.executescript("BEGIN IMMEDIATE;\n" + schema_sql)

        columns = ", ".join(PROCESSED_COLUMNS)
        placeholders = ", ".join("?" for _ in PROCESSED_COLUMNS)

        insert_sql = (
            f"INSERT INTO {ORDER_ITEMS_TABLE} ({columns}) VALUES ({placeholders})"
        )

        connection.executemany(
            insert_sql,
            dataframe.itertuples(
                index=False,
                name=None,
            ),
        )

        connection.commit()

        connection.execute("ANALYZE")
        connection.commit()

        connection.close()
        connection = None

        report = verify_database(
            dataframe,
            temporary_path,
        )

        os.replace(temporary_path, database_path)

        report["database_file"] = database_path.name
        report["database_size_bytes"] = database_path.stat().st_size

        logger.info(
            "Database built successfully: %s",
            database_path,
        )

        return report

    except (sqlite3.Error, OSError, ValueError) as exc:
        raise DatabaseError(f"Database creation failed: {exc}") from exc

    finally:
        if connection is not None:
            connection.close()

        if temporary_path is not None:
            temporary_path.unlink(missing_ok=True)


def build_production_database() -> dict[str, Any]:
    """Build the production database from the processed dataset."""
    dataframe = load_processed_dataset()

    return build_database(dataframe)
