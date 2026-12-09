"""Prepare validated Superstore data for relational database ingestion."""

import json
import logging
import os
from pathlib import Path
from tempfile import NamedTemporaryFile
from typing import Any

import numpy as np
import pandas as pd

from config.settings import (
    COLUMN_MAPPING,
    EXPECTED_COLUMNS,
    PREPROCESSING_REPORT_FILE,
    PROCESSED_COLUMNS,
    PROCESSED_DATA_ENCODING,
    PROCESSED_DATA_FILE,
    PROCESSED_DATE_FORMAT,
    SOURCE_DATE_FORMAT,
)
from src.data_validation import enforce_business_validation

logger = logging.getLogger(__name__)

INTEGER_COLUMNS = (
    "row_id",
    "quantity",
)

FLOAT_COLUMNS = (
    "sales",
    "discount",
    "profit",
)

DATE_COLUMNS = (
    "order_date",
    "ship_date",
)

TEXT_COLUMNS = tuple(
    column
    for column in PROCESSED_COLUMNS
    if column not in INTEGER_COLUMNS + FLOAT_COLUMNS
)

PROCESSED_DTYPES = {
    **dict.fromkeys(TEXT_COLUMNS, "string"),
    **dict.fromkeys(INTEGER_COLUMNS, "int64"),
    **dict.fromkeys(FLOAT_COLUMNS, "float64"),
}

FINANCIAL_TOLERANCE = 1e-8


class DataPreprocessingError(Exception):
    """Raised when preprocessing or reconciliation fails."""


def preprocess_dataset(dataframe: pd.DataFrame) -> pd.DataFrame:
    """Convert validated source records into database-ready records."""
    logger.info("Starting production data preprocessing.")

    enforce_business_validation(dataframe)

    processed = (
        dataframe.loc[:, list(EXPECTED_COLUMNS)]
        .rename(columns=COLUMN_MAPPING)
        .copy(deep=True)
    )

    for column in DATE_COLUMNS:
        processed[column] = (
            pd.to_datetime(
                processed[column],
                format=SOURCE_DATE_FORMAT,
                errors="raise",
            )
            .dt.strftime(PROCESSED_DATE_FORMAT)
            .astype("string")
        )

    for column in TEXT_COLUMNS:
        processed[column] = processed[column].astype("string")

    for column in INTEGER_COLUMNS:
        processed[column] = pd.to_numeric(
            processed[column],
            errors="raise",
        ).astype("int64")

    for column in FLOAT_COLUMNS:
        processed[column] = pd.to_numeric(
            processed[column],
            errors="raise",
        ).astype("float64")

    processed = processed.loc[:, list(PROCESSED_COLUMNS)]

    reconcile_datasets(dataframe, processed)

    logger.info(
        "Preprocessing completed: %d records, %d columns.",
        len(processed),
        len(processed.columns),
    )

    return processed


def calculate_reconciliation_metrics(
    dataframe: pd.DataFrame,
) -> dict[str, int | float]:
    """Calculate business metrics from standardized column names."""
    revenue = float(dataframe["sales"].sum())
    profit = float(dataframe["profit"].sum())
    orders = int(dataframe["order_id"].nunique())

    return {
        "records": int(len(dataframe)),
        "columns": int(len(dataframe.columns)),
        "unique_row_ids": int(dataframe["row_id"].nunique()),
        "unique_orders": orders,
        "unique_customers": int(dataframe["customer_id"].nunique()),
        "unique_products": int(dataframe["product_id"].nunique()),
        "total_quantity": int(dataframe["quantity"].sum()),
        "total_revenue": revenue,
        "total_profit": profit,
        "profit_margin_percentage": (profit / revenue * 100 if revenue else 0.0),
        "average_order_value": (revenue / orders if orders else 0.0),
        "average_discount_percentage": float(dataframe["discount"].mean() * 100),
        "loss_making_records": int((dataframe["profit"] < 0).sum()),
        "total_negative_profit": float(
            dataframe.loc[
                dataframe["profit"] < 0,
                "profit",
            ].sum()
        ),
    }


def reconcile_datasets(
    original: pd.DataFrame,
    processed: pd.DataFrame,
) -> dict[str, Any]:
    """Verify record-level integrity and business KPI preservation."""
    if tuple(processed.columns) != PROCESSED_COLUMNS:
        raise DataPreprocessingError(
            "Processed dataset schema does not match configuration."
        )

    if len(original) != len(processed):
        raise DataPreprocessingError("Record count changed during preprocessing.")

    if processed.isna().any().any():
        raise DataPreprocessingError("Processed dataset contains missing values.")

    if processed["row_id"].duplicated().any():
        raise DataPreprocessingError("Processed dataset contains duplicate row IDs.")

    if processed.duplicated().any():
        raise DataPreprocessingError("Processed dataset contains duplicate records.")

    standardized_original = original.rename(columns=COLUMN_MAPPING).loc[
        :, list(PROCESSED_COLUMNS)
    ]

    for column in TEXT_COLUMNS:
        expected = standardized_original[column].astype("string")

        if column in DATE_COLUMNS:
            expected = (
                pd.to_datetime(
                    expected,
                    format=SOURCE_DATE_FORMAT,
                    errors="raise",
                )
                .dt.strftime(PROCESSED_DATE_FORMAT)
                .astype("string")
            )

        actual = processed[column].astype("string")

        if not expected.reset_index(drop=True).equals(actual.reset_index(drop=True)):
            raise DataPreprocessingError(
                f"Record-level reconciliation failed for {column}."
            )

    for column in INTEGER_COLUMNS:
        expected = pd.to_numeric(
            standardized_original[column],
            errors="raise",
        ).to_numpy()

        actual = processed[column].to_numpy()

        if not np.array_equal(expected, actual):
            raise DataPreprocessingError(f"Integer reconciliation failed for {column}.")

    for column in FLOAT_COLUMNS:
        expected = pd.to_numeric(
            standardized_original[column],
            errors="raise",
        ).to_numpy(dtype=float)

        actual = processed[column].to_numpy(dtype=float)

        if not np.allclose(
            expected,
            actual,
            rtol=0,
            atol=FINANCIAL_TOLERANCE,
        ):
            raise DataPreprocessingError(
                f"Numerical reconciliation failed for {column}."
            )

    original_metrics = calculate_reconciliation_metrics(standardized_original)

    processed_metrics = calculate_reconciliation_metrics(processed)

    checks: list[dict[str, Any]] = []

    for metric, original_value in original_metrics.items():
        processed_value = processed_metrics[metric]

        if isinstance(original_value, int):
            passed = original_value == processed_value
        else:
            passed = bool(
                np.isclose(
                    original_value,
                    processed_value,
                    rtol=0,
                    atol=FINANCIAL_TOLERANCE,
                )
            )

        checks.append(
            {
                "metric": metric,
                "original": original_value,
                "processed": processed_value,
                "status": "PASS" if passed else "FAIL",
            }
        )

    failed_checks = sum(check["status"] == "FAIL" for check in checks)

    if failed_checks:
        raise DataPreprocessingError(
            f"{failed_checks} business KPI reconciliation checks failed."
        )

    return {
        "reconciliation_status": "PASS",
        "record_level_integrity": "PASS",
        "total_checks": len(checks),
        "passed_checks": len(checks),
        "failed_checks": failed_checks,
        "checks": checks,
    }


def load_processed_dataset(
    file_path: Path = PROCESSED_DATA_FILE,
) -> pd.DataFrame:
    """Load processed CSV while preserving identifiers and data types."""
    try:
        dataframe = pd.read_csv(
            file_path,
            encoding=PROCESSED_DATA_ENCODING,
            dtype=PROCESSED_DTYPES,
            float_precision="round_trip",
            keep_default_na=False,
        )
    except (OSError, UnicodeError, ValueError) as exc:
        raise DataPreprocessingError(
            f"Unable to load processed dataset: {file_path}"
        ) from exc

    if tuple(dataframe.columns) != PROCESSED_COLUMNS:
        raise DataPreprocessingError("Invalid processed dataset schema.")

    if dataframe.empty:
        raise DataPreprocessingError("Processed dataset is empty.")

    return dataframe


def save_processed_dataset(
    dataframe: pd.DataFrame,
    file_path: Path = PROCESSED_DATA_FILE,
) -> Path:
    """Export and verify the processed dataset before replacing output."""
    file_path = Path(file_path)
    file_path.parent.mkdir(parents=True, exist_ok=True)

    temporary_path: Path | None = None

    try:
        with NamedTemporaryFile(
            dir=file_path.parent,
            suffix=".tmp",
            delete=False,
        ) as temporary_file:
            temporary_path = Path(temporary_file.name)

        dataframe.to_csv(
            temporary_path,
            index=False,
            encoding=PROCESSED_DATA_ENCODING,
        )

        reloaded = load_processed_dataset(temporary_path)

        pd.testing.assert_frame_equal(
            dataframe.reset_index(drop=True),
            reloaded.reset_index(drop=True),
            check_exact=True,
        )

        os.replace(temporary_path, file_path)

    except (OSError, ValueError, AssertionError) as exc:
        raise DataPreprocessingError(
            "Processed dataset export verification failed."
        ) from exc

    finally:
        if temporary_path is not None:
            temporary_path.unlink(missing_ok=True)

    logger.info("Processed dataset saved: %s", file_path)

    return file_path


def generate_preprocessing_report(
    original: pd.DataFrame,
    processed: pd.DataFrame,
) -> dict[str, Any]:
    """Generate an auditable preprocessing summary."""
    reconciliation = reconcile_datasets(original, processed)

    return {
        "preprocessing_status": "PASS",
        "source_records": int(len(original)),
        "processed_records": int(len(processed)),
        "source_columns": int(len(original.columns)),
        "processed_columns": int(len(processed.columns)),
        "records_removed": int(len(original) - len(processed)),
        "missing_values": int(processed.isna().sum().sum()),
        "duplicate_records": int(processed.duplicated().sum()),
        "date_format": PROCESSED_DATE_FORMAT,
        "encoding": PROCESSED_DATA_ENCODING,
        "column_mapping": COLUMN_MAPPING,
        "processed_data_types": {
            column: str(dtype) for column, dtype in processed.dtypes.items()
        },
        "business_metrics": calculate_reconciliation_metrics(processed),
        "reconciliation": reconciliation,
    }


def save_preprocessing_report(
    report: dict[str, Any],
    file_path: Path = PREPROCESSING_REPORT_FILE,
) -> Path:
    """Save preprocessing results as a JSON report."""
    file_path = Path(file_path)
    file_path.parent.mkdir(parents=True, exist_ok=True)

    temporary_path: Path | None = None

    try:
        with NamedTemporaryFile(
            mode="w",
            encoding="utf-8",
            dir=file_path.parent,
            suffix=".tmp",
            delete=False,
        ) as temporary_file:
            temporary_path = Path(temporary_file.name)

            json.dump(
                report,
                temporary_file,
                indent=4,
                ensure_ascii=False,
                allow_nan=False,
            )

        os.replace(temporary_path, file_path)

    except (OSError, ValueError, TypeError) as exc:
        raise DataPreprocessingError("Unable to save preprocessing report.") from exc

    finally:
        if temporary_path is not None:
            temporary_path.unlink(missing_ok=True)

    logger.info("Preprocessing report saved: %s", file_path)

    return file_path
