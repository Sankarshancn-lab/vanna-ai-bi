"""Automated tests for production data preprocessing."""

import json
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from config.settings import PROCESSED_COLUMNS
from src.data_ingestion import load_dataset
from src.data_preprocessing import (
    DATE_COLUMNS,
    FLOAT_COLUMNS,
    INTEGER_COLUMNS,
    TEXT_COLUMNS,
    DataPreprocessingError,
    calculate_reconciliation_metrics,
    generate_preprocessing_report,
    load_processed_dataset,
    preprocess_dataset,
    reconcile_datasets,
    save_preprocessing_report,
    save_processed_dataset,
)
from src.data_validation import DataValidationError


@pytest.fixture(scope="module")
def raw_data() -> pd.DataFrame:
    """Load the source dataset once."""
    return load_dataset()


@pytest.fixture(scope="module")
def processed_data(raw_data: pd.DataFrame) -> pd.DataFrame:
    """Prepare database-ready data once."""
    return preprocess_dataset(raw_data)


def test_source_data_is_not_modified(
    raw_data: pd.DataFrame,
) -> None:
    """Verify preprocessing does not mutate the source dataset."""
    original = raw_data.copy(deep=True)

    preprocess_dataset(raw_data)

    pd.testing.assert_frame_equal(raw_data, original)


def test_processed_schema(
    processed_data: pd.DataFrame,
) -> None:
    """Verify standardized database column names."""
    assert tuple(processed_data.columns) == PROCESSED_COLUMNS
    assert len(processed_data.columns) == 21


def test_record_count_preserved(
    raw_data: pd.DataFrame,
    processed_data: pd.DataFrame,
) -> None:
    """Ensure preprocessing does not remove business records."""
    assert len(processed_data) == len(raw_data)


def test_no_missing_values(
    processed_data: pd.DataFrame,
) -> None:
    """Verify processed records contain no missing values."""
    assert not processed_data.isna().any().any()


def test_no_duplicate_records(
    processed_data: pd.DataFrame,
) -> None:
    """Verify processed records remain unique."""
    assert not processed_data.duplicated().any()


def test_unique_row_ids(
    processed_data: pd.DataFrame,
) -> None:
    """Verify primary key candidates remain unique."""
    assert processed_data["row_id"].is_unique


@pytest.mark.parametrize("column", INTEGER_COLUMNS)
def test_integer_data_types(
    processed_data: pd.DataFrame,
    column: str,
) -> None:
    """Verify integer database columns."""
    assert pd.api.types.is_integer_dtype(processed_data[column])


@pytest.mark.parametrize("column", FLOAT_COLUMNS)
def test_float_data_types(
    processed_data: pd.DataFrame,
    column: str,
) -> None:
    """Verify numerical database columns."""
    assert pd.api.types.is_float_dtype(processed_data[column])


@pytest.mark.parametrize("column", TEXT_COLUMNS)
def test_text_data_types(
    processed_data: pd.DataFrame,
    column: str,
) -> None:
    """Verify text columns retain string types."""
    assert isinstance(
        processed_data[column].dtype,
        pd.StringDtype,
    )


@pytest.mark.parametrize("column", DATE_COLUMNS)
def test_iso_date_format(
    processed_data: pd.DataFrame,
    column: str,
) -> None:
    """Verify standardized ISO date representation."""
    assert processed_data[column].str.fullmatch(r"\d{4}-\d{2}-\d{2}").all()

    parsed = pd.to_datetime(
        processed_data[column],
        format="%Y-%m-%d",
        errors="raise",
    )

    assert parsed.notna().all()


def test_shipping_date_sequence(
    processed_data: pd.DataFrame,
) -> None:
    """Verify shipping dates do not precede order dates."""
    assert (processed_data["ship_date"] >= processed_data["order_date"]).all()


@pytest.mark.parametrize(
    ("source", "target"),
    [
        ("Row ID", "row_id"),
        ("Order ID", "order_id"),
        ("Customer ID", "customer_id"),
        ("Product ID", "product_id"),
        ("Postal Code", "postal_code"),
    ],
)
def test_identifiers_preserved(
    raw_data: pd.DataFrame,
    processed_data: pd.DataFrame,
    source: str,
    target: str,
) -> None:
    """Ensure identifiers and postal codes remain unchanged."""
    pd.testing.assert_series_equal(
        raw_data[source].astype("string"),
        processed_data[target].astype("string"),
        check_names=False,
    )


@pytest.mark.parametrize(
    ("source", "target"),
    [
        ("Sales", "sales"),
        ("Profit", "profit"),
        ("Discount", "discount"),
        ("Quantity", "quantity"),
    ],
)
def test_numerical_values_preserved(
    raw_data: pd.DataFrame,
    processed_data: pd.DataFrame,
    source: str,
    target: str,
) -> None:
    """Verify original numerical values are preserved."""
    np.testing.assert_allclose(
        raw_data[source],
        processed_data[target],
        rtol=0,
        atol=0,
    )


def test_negative_profits_preserved(
    raw_data: pd.DataFrame,
    processed_data: pd.DataFrame,
) -> None:
    """Ensure legitimate business losses are retained."""
    assert (processed_data["profit"] < 0).sum() == (raw_data["Profit"] < 0).sum()


def test_business_metrics(
    raw_data: pd.DataFrame,
    processed_data: pd.DataFrame,
) -> None:
    """Verify independently calculated business metrics."""
    metrics = calculate_reconciliation_metrics(processed_data)

    revenue = raw_data["Sales"].sum()
    profit = raw_data["Profit"].sum()
    orders = raw_data["Order ID"].nunique()

    assert metrics["total_revenue"] == pytest.approx(
        revenue,
        rel=0,
        abs=1e-8,
    )

    assert metrics["total_profit"] == pytest.approx(
        profit,
        rel=0,
        abs=1e-8,
    )

    assert metrics["unique_orders"] == orders

    assert metrics["unique_customers"] == (raw_data["Customer ID"].nunique())

    assert metrics["unique_products"] == (raw_data["Product ID"].nunique())

    assert metrics["total_quantity"] == (raw_data["Quantity"].sum())

    assert metrics["profit_margin_percentage"] == pytest.approx(profit / revenue * 100)

    assert metrics["average_order_value"] == pytest.approx(revenue / orders)


def test_reconciliation_passes(
    raw_data: pd.DataFrame,
    processed_data: pd.DataFrame,
) -> None:
    """Verify all business reconciliation checks pass."""
    report = reconcile_datasets(raw_data, processed_data)

    assert report["reconciliation_status"] == "PASS"
    assert report["record_level_integrity"] == "PASS"
    assert report["failed_checks"] == 0
    assert report["passed_checks"] == report["total_checks"]


def test_invalid_source_rejected(
    raw_data: pd.DataFrame,
) -> None:
    """Reject source records violating business rules."""
    invalid = raw_data.copy(deep=True)

    invalid.loc[invalid.index[0], "Sales"] = -100.0

    with pytest.raises(DataValidationError):
        preprocess_dataset(invalid)


def test_reconciliation_rejects_missing_records(
    raw_data: pd.DataFrame,
    processed_data: pd.DataFrame,
) -> None:
    """Detect records removed during preprocessing."""
    invalid = processed_data.iloc[:-1].copy()

    with pytest.raises(
        DataPreprocessingError,
        match="Record count changed",
    ):
        reconcile_datasets(raw_data, invalid)


def test_reconciliation_rejects_schema_changes(
    raw_data: pd.DataFrame,
    processed_data: pd.DataFrame,
) -> None:
    """Detect unauthorized schema changes."""
    invalid = processed_data.drop(columns=["sales"])

    with pytest.raises(
        DataPreprocessingError,
        match="schema",
    ):
        reconcile_datasets(raw_data, invalid)


def test_reconciliation_rejects_changed_revenue(
    raw_data: pd.DataFrame,
    processed_data: pd.DataFrame,
) -> None:
    """Detect modified financial values."""
    invalid = processed_data.copy(deep=True)

    invalid.loc[invalid.index[0], "sales"] += 100.0

    with pytest.raises(
        DataPreprocessingError,
        match="Numerical reconciliation",
    ):
        reconcile_datasets(raw_data, invalid)


def test_reconciliation_rejects_changed_identifiers(
    raw_data: pd.DataFrame,
    processed_data: pd.DataFrame,
) -> None:
    """Detect altered business identifiers."""
    invalid = processed_data.copy(deep=True)

    invalid.loc[invalid.index[0], "customer_id"] = "INVALID-ID"

    with pytest.raises(
        DataPreprocessingError,
        match="Record-level reconciliation",
    ):
        reconcile_datasets(raw_data, invalid)


def test_reconciliation_rejects_duplicate_row_ids(
    raw_data: pd.DataFrame,
    processed_data: pd.DataFrame,
) -> None:
    """Detect duplicate primary key candidates."""
    invalid = processed_data.copy(deep=True)

    invalid.loc[invalid.index[1], "row_id"] = invalid.iloc[0]["row_id"]

    with pytest.raises(
        DataPreprocessingError,
        match="duplicate row IDs",
    ):
        reconcile_datasets(raw_data, invalid)


def test_csv_export_round_trip(
    processed_data: pd.DataFrame,
    tmp_path: Path,
) -> None:
    """Verify exported data can be reloaded without changes."""
    output = tmp_path / "processed.csv"

    result = save_processed_dataset(
        processed_data,
        output,
    )

    assert result.exists()
    assert result.stat().st_size > 0

    reloaded = load_processed_dataset(result)

    pd.testing.assert_frame_equal(
        processed_data.reset_index(drop=True),
        reloaded.reset_index(drop=True),
        check_exact=True,
    )


def test_missing_processed_file(
    tmp_path: Path,
) -> None:
    """Verify meaningful handling of missing processed datasets."""
    with pytest.raises(DataPreprocessingError):
        load_processed_dataset(tmp_path / "missing.csv")


def test_invalid_processed_schema(
    tmp_path: Path,
) -> None:
    """Reject CSV files containing incorrect columns."""
    invalid_file = tmp_path / "invalid.csv"

    invalid_file.write_text(
        "incorrect_column\n123\n",
        encoding="utf-8",
    )

    with pytest.raises(DataPreprocessingError):
        load_processed_dataset(invalid_file)


def test_preprocessing_report(
    raw_data: pd.DataFrame,
    processed_data: pd.DataFrame,
) -> None:
    """Verify preprocessing audit report contents."""
    report = generate_preprocessing_report(
        raw_data,
        processed_data,
    )

    assert report["preprocessing_status"] == "PASS"
    assert report["records_removed"] == 0
    assert report["missing_values"] == 0
    assert report["duplicate_records"] == 0
    assert report["processed_columns"] == 21
    assert report["reconciliation"]["failed_checks"] == 0


def test_report_export(
    raw_data: pd.DataFrame,
    processed_data: pd.DataFrame,
    tmp_path: Path,
) -> None:
    """Verify JSON report export and reload."""
    report = generate_preprocessing_report(
        raw_data,
        processed_data,
    )

    output = save_preprocessing_report(
        report,
        tmp_path / "preprocessing_report.json",
    )

    assert output.exists()

    with output.open(encoding="utf-8") as file:
        reloaded = json.load(file)

    assert reloaded == report
