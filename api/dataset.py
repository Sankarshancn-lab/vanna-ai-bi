"""Read-only dataset metadata and measured data-quality checks."""

from typing import Any

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from config.settings import PROCESSED_COLUMNS
from src.database_manager import readonly_connection

router = APIRouter(prefix="/api/v1/analytics", tags=["Dataset"])


class FieldInfo(BaseModel):
    name: str
    type: str
    required: bool
    primary_key: bool


class DatasetInfo(BaseModel):
    table: str
    rows: int
    orders: int
    customers: int
    products: int
    first_date: str | None
    last_date: str | None
    fields: list[FieldInfo]
    indexes: list[str]
    null_rows: int
    duplicate_row_ids: int
    invalid_ship_dates: int
    invalid_quantity: int
    invalid_discount: int


def inspect_dataset(connection: Any) -> DatasetInfo:
    info = connection.execute("PRAGMA table_info(order_items)").fetchall()
    # Verify the expected schema before choosing identifiers from the config.
    if tuple(row[1] for row in info) != tuple(PROCESSED_COLUMNS):
        raise ValueError("Unexpected business database schema.")
    fields = [
        FieldInfo(
            name=row[1],
            type=row[2],
            required=bool(row[3] or row[5]),
            primary_key=bool(row[5]),
        )
        for row in info
    ]
    indexes = sorted(
        row[1] for row in connection.execute("PRAGMA index_list(order_items)")
    )
    # Config columns are trusted; quote identifiers defensively.
    null_expression = " OR ".join(
        '"' + name.replace('"', '""') + '" IS NULL' for name in PROCESSED_COLUMNS
    )
    row = connection.execute(f"""
        SELECT COUNT(*), COUNT(DISTINCT order_id), COUNT(DISTINCT customer_id),
          COUNT(DISTINCT product_id), MIN(order_date), MAX(order_date),
          COALESCE(SUM(CASE WHEN {null_expression} THEN 1 ELSE 0 END), 0),
          COUNT(row_id) - COUNT(DISTINCT row_id),
          COALESCE(SUM(CASE WHEN julianday(ship_date) IS NULL
            OR julianday(order_date) IS NULL
            OR julianday(ship_date) < julianday(order_date) THEN 1 ELSE 0 END), 0),
          COALESCE(SUM(CASE WHEN quantity <= 0 OR quantity IS NULL
            THEN 1 ELSE 0 END), 0),
          COALESCE(SUM(CASE WHEN discount < 0 OR discount > 1
            OR discount IS NULL THEN 1 ELSE 0 END), 0)
        FROM order_items
    """).fetchone()
    keys = (
        "rows",
        "orders",
        "customers",
        "products",
        "first_date",
        "last_date",
        "null_rows",
        "duplicate_row_ids",
        "invalid_ship_dates",
        "invalid_quantity",
        "invalid_discount",
    )
    return DatasetInfo(
        table="order_items",
        fields=fields,
        indexes=indexes,
        **dict(zip(keys, row, strict=True)),
    )


@router.get("/dataset", response_model=DatasetInfo)
def dataset() -> DatasetInfo:
    try:
        with readonly_connection() as connection:
            connection.execute("BEGIN")
            return inspect_dataset(connection)
    except Exception as exc:
        raise HTTPException(
            status_code=503, detail="Dataset metadata is currently unavailable."
        ) from exc
