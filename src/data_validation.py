"""Validate business-level data quality rules for Superstore."""

import logging
from typing import Any

import numpy as np
import pandas as pd

from src.data_ingestion import validate_schema
from src.data_profiling import DATE_FORMAT, NUMERIC_COLUMNS

logger = logging.getLogger(__name__)

REQUIRED_IDENTIFIERS = (
    "Row ID",
    "Order ID",
    "Customer ID",
    "Product ID",
)

ORDER_LEVEL_COLUMNS = (
    "Customer ID",
    "Order Date",
    "Ship Date",
    "Ship Mode",
    "Segment",
    "Country",
    "City",
    "State",
    "Postal Code",
    "Region",
)


class DataValidationError(Exception):
    """Raised when business data validation fails."""


def validate_business_data(
    dataframe: pd.DataFrame,
) -> dict[str, Any]:
    """Evaluate structural and business-level data quality rules."""
    validate_schema(dataframe)

    logger.info("Starting business data validation.")

    checks: list[dict[str, Any]] = []

    def add_check(
        name: str,
        invalid_count: int,
        description: str,
        unit: str = "rows",
    ) -> None:
        """Record the outcome of a business validation rule."""
        checks.append(
            {
                "check": name,
                "description": description,
                "invalid_count": int(invalid_count),
                "unit": unit,
                "status": "PASS" if invalid_count == 0 else "FAIL",
            }
        )

    add_check(
        "missing_values",
        int(dataframe.isna().any(axis=1).sum()),
        "Records must not contain missing values.",
    )

    add_check(
        "duplicate_records",
        int(dataframe.duplicated().sum()),
        "Exact duplicate records are not permitted.",
    )

    add_check(
        "duplicate_row_ids",
        int(dataframe["Row ID"].duplicated().sum()),
        "Row identifiers must be unique.",
    )

    for column in REQUIRED_IDENTIFIERS:
        values = dataframe[column].astype("string")

        invalid = values.isna() | values.str.strip().eq("").fillna(False)

        add_check(
            f"valid_{column.lower().replace(' ', '_')}",
            int(invalid.sum()),
            f"{column} must not be missing or blank.",
        )

    numeric = dataframe[list(NUMERIC_COLUMNS)].apply(
        pd.to_numeric,
        errors="coerce",
    )

    finite_mask = np.isfinite(numeric.to_numpy(dtype=float, na_value=np.nan))

    add_check(
        "finite_numeric_values",
        int((~finite_mask.all(axis=1)).sum()),
        "All numerical business values must be finite.",
    )

    row_ids = pd.to_numeric(
        dataframe["Row ID"],
        errors="coerce",
    )

    invalid_row_ids = (
        row_ids.isna() | ~np.isfinite(row_ids) | (row_ids <= 0) | (row_ids % 1 != 0)
    )

    add_check(
        "positive_integer_row_ids",
        int(invalid_row_ids.sum()),
        "Row IDs must be positive integers.",
    )

    sales = numeric["Sales"]

    add_check(
        "positive_sales",
        int((sales.isna() | (sales <= 0)).sum()),
        "Sales values must be greater than zero.",
    )

    quantity = numeric["Quantity"]

    invalid_quantity = quantity.isna() | (quantity <= 0) | (quantity % 1 != 0)

    add_check(
        "positive_integer_quantity",
        int(invalid_quantity.sum()),
        "Quantity must be a positive integer.",
    )

    discount = numeric["Discount"]

    invalid_discount = discount.isna() | (discount < 0) | (discount > 1)

    add_check(
        "valid_discount_range",
        int(invalid_discount.sum()),
        "Discount must be between zero and one.",
    )

    order_dates = pd.to_datetime(
        dataframe["Order Date"],
        format=DATE_FORMAT,
        errors="coerce",
    )

    ship_dates = pd.to_datetime(
        dataframe["Ship Date"],
        format=DATE_FORMAT,
        errors="coerce",
    )

    add_check(
        "valid_order_dates",
        int(order_dates.isna().sum()),
        "Order dates must follow the expected source format.",
    )

    add_check(
        "valid_ship_dates",
        int(ship_dates.isna().sum()),
        "Shipping dates must follow the expected source format.",
    )

    add_check(
        "valid_shipping_sequence",
        int((ship_dates < order_dates).sum()),
        "Shipping dates must not precede order dates.",
    )

    text_columns = dataframe.select_dtypes(include=["object", "string"]).columns

    blank_text_rows = pd.Series(
        False,
        index=dataframe.index,
    )

    for column in text_columns:
        blank_text_rows |= (
            dataframe[column].astype("string").str.strip().eq("").fillna(False)
        )

    add_check(
        "nonblank_text_fields",
        int(blank_text_rows.sum()),
        "Text fields must not contain blank values.",
    )

    order_consistency = (
        dataframe.groupby("Order ID", dropna=False)[list(ORDER_LEVEL_COLUMNS)]
        .nunique(dropna=False)
        .gt(1)
        .any(axis=1)
    )

    inconsistent_orders = int(order_consistency.sum())

    add_check(
        "order_level_consistency",
        inconsistent_orders,
        "Records sharing an order ID must have consistent order details.",
        unit="orders",
    )

    passed_checks = sum(check["status"] == "PASS" for check in checks)

    failed_checks = len(checks) - passed_checks

    result = {
        "total_checks": len(checks),
        "passed_checks": passed_checks,
        "failed_checks": failed_checks,
        "validation_status": ("PASS" if failed_checks == 0 else "FAIL"),
        "checks": checks,
    }

    logger.info(
        "Business validation completed: %d passed, %d failed.",
        passed_checks,
        failed_checks,
    )

    return result


def enforce_business_validation(
    dataframe: pd.DataFrame,
) -> dict[str, Any]:
    """Reject datasets that fail mandatory business validation rules."""
    result = validate_business_data(dataframe)

    if result["failed_checks"] > 0:
        failed_rules = [
            check["check"] for check in result["checks"] if check["status"] == "FAIL"
        ]

        raise DataValidationError(
            "Business validation failed: " + ", ".join(failed_rules)
        )

    return result
