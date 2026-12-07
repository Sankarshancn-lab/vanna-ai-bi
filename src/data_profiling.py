"""Generate statistical and business profiles for the Superstore dataset."""

import logging
from typing import Any

import numpy as np
import pandas as pd

from src.data_ingestion import validate_schema

logger = logging.getLogger(__name__)

NUMERIC_COLUMNS = (
    "Sales",
    "Quantity",
    "Discount",
    "Profit",
)

CATEGORICAL_COLUMNS = (
    "Ship Mode",
    "Segment",
    "Country",
    "Region",
    "State",
    "City",
    "Category",
    "Sub-Category",
)

DATE_FORMAT = "%m/%d/%Y"


def safe_divide(numerator: float, denominator: float) -> float:
    """Divide two values safely when the denominator may be zero."""
    return float(numerator / denominator) if denominator != 0 else 0.0


def profile_structure(dataframe: pd.DataFrame) -> dict[str, Any]:
    """Generate dataset-level structural statistics."""
    rows, columns = dataframe.shape

    return {
        "total_rows": int(rows),
        "total_columns": int(columns),
        "missing_values": int(dataframe.isna().sum().sum()),
        "missing_percentage": round(
            safe_divide(
                dataframe.isna().sum().sum(),
                rows * columns,
            )
            * 100,
            4,
        ),
        "duplicate_rows": int(dataframe.duplicated().sum()),
        "duplicate_row_ids": int(dataframe["Row ID"].duplicated().sum()),
        "memory_usage_mb": round(
            dataframe.memory_usage(deep=True).sum() / (1024**2),
            4,
        ),
    }


def profile_columns(dataframe: pd.DataFrame) -> list[dict[str, Any]]:
    """Generate completeness and cardinality statistics for each column."""
    results = []

    for column in dataframe.columns:
        series = dataframe[column]
        missing_count = int(series.isna().sum())

        results.append(
            {
                "column": str(column),
                "data_type": str(series.dtype),
                "non_null_count": int(series.notna().sum()),
                "missing_count": missing_count,
                "missing_percentage": round(
                    safe_divide(missing_count, len(series)) * 100,
                    4,
                ),
                "unique_values": int(series.nunique()),
            }
        )

    return results


def profile_numeric(dataframe: pd.DataFrame) -> dict[str, Any]:
    """Generate descriptive statistics for numerical business fields."""
    results = {}

    for column in NUMERIC_COLUMNS:
        numeric = pd.to_numeric(
            dataframe[column],
            errors="coerce",
        )

        finite_mask = np.isfinite(numeric.to_numpy(dtype=float, na_value=np.nan))
        series = numeric[finite_mask]

        if series.empty:
            results[column] = {
                "valid_count": 0,
                "invalid_or_missing_count": int(len(numeric)),
            }
            continue

        q1 = float(series.quantile(0.25))
        q3 = float(series.quantile(0.75))
        iqr = q3 - q1

        lower_bound = q1 - 1.5 * iqr
        upper_bound = q3 + 1.5 * iqr

        outlier_mask = (series < lower_bound) | (series > upper_bound)

        results[column] = {
            "valid_count": int(series.count()),
            "invalid_or_missing_count": int(len(numeric) - len(series)),
            "minimum": float(series.min()),
            "maximum": float(series.max()),
            "mean": float(series.mean()),
            "median": float(series.median()),
            "standard_deviation": (float(series.std()) if len(series) > 1 else None),
            "skewness": (float(series.skew()) if len(series) > 2 else None),
            "q1": q1,
            "q3": q3,
            "iqr": iqr,
            "percentile_95": float(series.quantile(0.95)),
            "percentile_99": float(series.quantile(0.99)),
            "zero_count": int((series == 0).sum()),
            "negative_count": int((series < 0).sum()),
            "iqr_outlier_count": int(outlier_mask.sum()),
        }

    return results


def profile_categorical(
    dataframe: pd.DataFrame,
) -> dict[str, Any]:
    """Generate frequency distributions for categorical fields."""
    results = {}

    for column in CATEGORICAL_COLUMNS:
        series = dataframe[column]
        frequencies = series.value_counts(dropna=True)

        top_values = {
            str(value): int(count) for value, count in frequencies.head(10).items()
        }

        results[column] = {
            "unique_values": int(series.nunique()),
            "most_frequent": (
                str(frequencies.index[0]) if not frequencies.empty else None
            ),
            "top_10_frequencies": top_values,
        }

    return results


def profile_dates(dataframe: pd.DataFrame) -> dict[str, Any]:
    """Analyze order dates, shipping dates and shipping durations."""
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

    shipping_days = (ship_dates - order_dates).dt.days

    valid_shipping = shipping_days.dropna()
    nonnegative_shipping = valid_shipping[valid_shipping >= 0]

    return {
        "earliest_order_date": (
            order_dates.min().strftime("%Y-%m-%d")
            if order_dates.notna().any()
            else None
        ),
        "latest_order_date": (
            order_dates.max().strftime("%Y-%m-%d")
            if order_dates.notna().any()
            else None
        ),
        "earliest_ship_date": (
            ship_dates.min().strftime("%Y-%m-%d") if ship_dates.notna().any() else None
        ),
        "latest_ship_date": (
            ship_dates.max().strftime("%Y-%m-%d") if ship_dates.notna().any() else None
        ),
        "invalid_or_missing_order_dates": int(order_dates.isna().sum()),
        "invalid_or_missing_ship_dates": int(ship_dates.isna().sum()),
        "negative_shipping_duration_count": int((shipping_days < 0).sum()),
        "same_day_shipping_count": int((shipping_days == 0).sum()),
        "average_shipping_days": (
            round(float(nonnegative_shipping.mean()), 4)
            if not nonnegative_shipping.empty
            else None
        ),
        "median_shipping_days": (
            float(nonnegative_shipping.median())
            if not nonnegative_shipping.empty
            else None
        ),
        "maximum_shipping_days": (
            int(nonnegative_shipping.max()) if not nonnegative_shipping.empty else None
        ),
    }


def calculate_business_kpis(
    dataframe: pd.DataFrame,
) -> dict[str, Any]:
    """Calculate business metrics at the correct aggregation level."""
    numeric = dataframe[list(NUMERIC_COLUMNS)].apply(
        pd.to_numeric,
        errors="coerce",
    )

    if not np.isfinite(numeric.to_numpy(dtype=float, na_value=np.nan)).all():
        raise ValueError("Business KPIs require finite, valid numerical values.")

    total_sales = float(numeric["Sales"].sum())
    total_profit = float(numeric["Profit"].sum())
    total_quantity = float(numeric["Quantity"].sum())

    total_orders = int(dataframe["Order ID"].nunique())
    total_customers = int(dataframe["Customer ID"].nunique())
    total_products = int(dataframe["Product ID"].nunique())
    total_line_items = int(len(dataframe))

    loss_making = numeric["Profit"] < 0

    return {
        "total_revenue": round(total_sales, 4),
        "total_profit": round(total_profit, 4),
        "profit_margin_percentage": round(
            safe_divide(total_profit, total_sales) * 100,
            4,
        ),
        "total_orders": total_orders,
        "total_customers": total_customers,
        "total_products": total_products,
        "total_line_items": total_line_items,
        "total_quantity_sold": total_quantity,
        "average_order_value": round(
            safe_divide(total_sales, total_orders),
            4,
        ),
        "average_profit_per_order": round(
            safe_divide(total_profit, total_orders),
            4,
        ),
        "average_revenue_per_customer": round(
            safe_divide(total_sales, total_customers),
            4,
        ),
        "average_line_items_per_order": round(
            safe_divide(total_line_items, total_orders),
            4,
        ),
        "average_discount_percentage": round(
            float(numeric["Discount"].mean()) * 100,
            4,
        ),
        "loss_making_line_items": int(loss_making.sum()),
        "loss_making_line_item_percentage": round(
            safe_divide(loss_making.sum(), total_line_items) * 100,
            4,
        ),
        "total_negative_profit": round(
            float(numeric.loc[loss_making, "Profit"].sum()),
            4,
        ),
    }


def profile_business_dimension(
    dataframe: pd.DataFrame,
    dimension: str,
) -> list[dict[str, Any]]:
    """Calculate business performance across a categorical dimension."""
    if dimension not in dataframe.columns:
        raise ValueError(f"Unknown business dimension: {dimension}")

    working = dataframe[[dimension, "Sales", "Profit", "Quantity", "Order ID"]].copy()

    for column in ("Sales", "Profit", "Quantity"):
        working[column] = pd.to_numeric(
            working[column],
            errors="raise",
        )

    if not np.isfinite(
        working[["Sales", "Profit", "Quantity"]].to_numpy(
            dtype=float,
            na_value=np.nan,
        )
    ).all():
        raise ValueError("Business dimension contains invalid values.")

    grouped = (
        working.groupby(dimension, dropna=False)
        .agg(
            revenue=("Sales", "sum"),
            profit=("Profit", "sum"),
            quantity=("Quantity", "sum"),
            unique_orders=("Order ID", "nunique"),
            line_items=("Order ID", "size"),
        )
        .reset_index()
        .sort_values("revenue", ascending=False)
    )

    results = []

    for record in grouped.to_dict(orient="records"):
        results.append(
            {
                "dimension": (
                    str(record[dimension]) if pd.notna(record[dimension]) else None
                ),
                "revenue": round(float(record["revenue"]), 4),
                "profit": round(float(record["profit"]), 4),
                "quantity": float(record["quantity"]),
                "unique_orders": int(record["unique_orders"]),
                "line_items": int(record["line_items"]),
                "profit_margin_percentage": round(
                    safe_divide(
                        record["profit"],
                        record["revenue"],
                    )
                    * 100,
                    4,
                ),
            }
        )

    return results


def generate_data_profile(
    dataframe: pd.DataFrame,
) -> dict[str, Any]:
    """Generate the complete statistical and business data profile."""
    validate_schema(dataframe)

    logger.info("Starting comprehensive dataset profiling.")

    profile = {
        "structure": profile_structure(dataframe),
        "columns": profile_columns(dataframe),
        "numerical_analysis": profile_numeric(dataframe),
        "categorical_analysis": profile_categorical(dataframe),
        "temporal_analysis": profile_dates(dataframe),
        "business_kpis": calculate_business_kpis(dataframe),
        "business_dimensions": {
            dimension: profile_business_dimension(
                dataframe,
                dimension,
            )
            for dimension in (
                "Region",
                "Segment",
                "Category",
                "Sub-Category",
                "Ship Mode",
            )
        },
    }

    logger.info("Comprehensive dataset profiling completed.")

    return profile
