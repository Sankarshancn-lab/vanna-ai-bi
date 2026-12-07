"""Load and validate the structure of the Superstore source dataset."""

import hashlib
import logging
from pathlib import Path

import pandas as pd

from config.settings import (
    DATASET_ENCODING,
    EXPECTED_COLUMNS,
    RAW_DATA_FILE,
)

logger = logging.getLogger(__name__)


class DataIngestionError(Exception):
    """Raised when the source dataset cannot be loaded or validated."""


def calculate_file_hash(file_path: Path) -> str:
    """Calculate the SHA-256 fingerprint of a file."""
    sha256 = hashlib.sha256()

    try:
        with file_path.open("rb") as file:
            for chunk in iter(lambda: file.read(8192), b""):
                sha256.update(chunk)
    except OSError as exc:
        raise DataIngestionError(
            f"Unable to calculate file fingerprint: {file_path}"
        ) from exc

    return sha256.hexdigest()


def validate_schema(dataframe: pd.DataFrame) -> None:
    """Validate the source dataset against its expected column schema."""
    if not dataframe.columns.is_unique:
        raise DataIngestionError("Dataset contains duplicate column names.")

    actual_columns = set(dataframe.columns)
    expected_columns = set(EXPECTED_COLUMNS)

    missing_columns = expected_columns - actual_columns
    unexpected_columns = actual_columns - expected_columns

    if missing_columns or unexpected_columns:
        raise DataIngestionError(
            "Dataset schema mismatch. "
            f"Missing columns: {sorted(missing_columns)}. "
            f"Unexpected columns: {sorted(unexpected_columns)}."
        )

    if dataframe.empty:
        raise DataIngestionError("The dataset contains no records.")


def load_dataset(
    file_path: Path = RAW_DATA_FILE,
    encoding: str = DATASET_ENCODING,
) -> pd.DataFrame:
    """Load the original CSV and validate its expected structure."""
    file_path = Path(file_path)

    if not file_path.is_file():
        raise DataIngestionError(f"Dataset file not found: {file_path}")

    if file_path.suffix.lower() != ".csv":
        raise DataIngestionError(f"Unsupported dataset format: {file_path.suffix}")

    logger.info("Loading dataset from %s", file_path)

    try:
        dataframe = pd.read_csv(
            file_path,
            encoding=encoding,
            low_memory=False,
            dtype={
                "Row ID": "Int64",
                "Order ID": "string",
                "Customer ID": "string",
                "Product ID": "string",
                "Postal Code": "string",
            },
        )
    except (
        OSError,
        UnicodeError,
        ValueError,
        pd.errors.ParserError,
        pd.errors.EmptyDataError,
    ) as exc:
        raise DataIngestionError(f"Failed to read dataset: {file_path}") from exc

    validate_schema(dataframe)

    logger.info(
        "Dataset loaded successfully: %d rows, %d columns",
        dataframe.shape[0],
        dataframe.shape[1],
    )

    return dataframe
