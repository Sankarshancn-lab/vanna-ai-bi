"""Automated tests for source dataset ingestion."""

import hashlib
from pathlib import Path

import pandas as pd
import pytest

from config.settings import EXPECTED_COLUMNS
from src.data_ingestion import (
    DataIngestionError,
    calculate_file_hash,
    load_dataset,
    validate_schema,
)


@pytest.fixture
def valid_dataframe() -> pd.DataFrame:
    """Create a minimal valid dataset structure."""
    return pd.DataFrame(
        {column: [1 if column == "Row ID" else "sample"] for column in EXPECTED_COLUMNS}
    )


def test_valid_schema(valid_dataframe: pd.DataFrame) -> None:
    """Accept a nonempty dataset with the expected columns."""
    validate_schema(valid_dataframe)


def test_missing_column(valid_dataframe: pd.DataFrame) -> None:
    """Reject a dataset with a missing required column."""
    dataframe = valid_dataframe.drop(columns=["Sales"])

    with pytest.raises(DataIngestionError, match="Missing columns"):
        validate_schema(dataframe)


def test_unexpected_column(valid_dataframe: pd.DataFrame) -> None:
    """Reject a dataset containing an unexpected column."""
    dataframe = valid_dataframe.assign(Unknown="value")

    with pytest.raises(DataIngestionError, match="Unexpected columns"):
        validate_schema(dataframe)


def test_empty_dataset() -> None:
    """Reject a dataset without records."""
    dataframe = pd.DataFrame(columns=EXPECTED_COLUMNS)

    with pytest.raises(DataIngestionError, match="no records"):
        validate_schema(dataframe)


def test_missing_file(tmp_path: Path) -> None:
    """Reject a nonexistent source file."""
    with pytest.raises(DataIngestionError, match="not found"):
        load_dataset(tmp_path / "missing.csv")


def test_unsupported_file_format(tmp_path: Path) -> None:
    """Reject unsupported dataset formats."""
    file_path = tmp_path / "dataset.txt"
    file_path.write_text("sample", encoding="utf-8")

    with pytest.raises(DataIngestionError, match="Unsupported"):
        load_dataset(file_path)


def test_file_hash(tmp_path: Path) -> None:
    """Verify SHA-256 fingerprint calculation."""
    file_path = tmp_path / "sample.csv"
    content = b"Sales,Profit\n100,20\n"
    file_path.write_bytes(content)

    expected_hash = hashlib.sha256(content).hexdigest()

    assert calculate_file_hash(file_path) == expected_hash


def test_load_valid_csv(
    tmp_path: Path,
    valid_dataframe: pd.DataFrame,
) -> None:
    """Verify successful CSV ingestion."""
    file_path = tmp_path / "valid.csv"
    valid_dataframe.to_csv(file_path, index=False)

    result = load_dataset(file_path)

    assert result.shape == (1, len(EXPECTED_COLUMNS))


def test_postal_code_preservation(
    tmp_path: Path,
    valid_dataframe: pd.DataFrame,
) -> None:
    """Ensure leading zeros in postal codes are preserved."""
    dataframe = valid_dataframe.copy()
    dataframe["Postal Code"] = "02108"

    file_path = tmp_path / "postal_codes.csv"
    dataframe.to_csv(file_path, index=False)

    result = load_dataset(file_path)

    assert result.loc[0, "Postal Code"] == "02108"


def test_empty_csv_file(tmp_path: Path) -> None:
    """Reject an empty CSV file."""
    file_path = tmp_path / "empty.csv"
    file_path.touch()

    with pytest.raises(DataIngestionError, match="Failed to read"):
        load_dataset(file_path)


def test_file_hash_missing_file(tmp_path: Path) -> None:
    """Handle fingerprint calculation for a nonexistent file."""
    file_path = tmp_path / "missing.csv"

    with pytest.raises(
        DataIngestionError,
        match="Unable to calculate file fingerprint",
    ):
        calculate_file_hash(file_path)


def test_duplicate_column_names(
    valid_dataframe: pd.DataFrame,
) -> None:
    """Reject a dataset containing duplicate column names."""
    dataframe = pd.concat(
        [valid_dataframe, valid_dataframe[["Sales"]]],
        axis=1,
    )

    with pytest.raises(
        DataIngestionError,
        match="duplicate column names",
    ):
        validate_schema(dataframe)
