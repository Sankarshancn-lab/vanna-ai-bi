"""Verify source dataset ingestion and structural integrity."""

import logging

from config.settings import RAW_DATA_FILE
from src.data_ingestion import (
    DataIngestionError,
    calculate_file_hash,
    load_dataset,
)


def main() -> int:
    """Run dataset ingestion verification."""
    logging.basicConfig(
        level=logging.INFO,
        format="%(levelname)s | %(message)s",
    )

    print("=" * 72)
    print("SUPERSTORE DATASET INGESTION VERIFICATION")
    print("=" * 72)

    try:
        dataframe = load_dataset()
        fingerprint = calculate_file_hash(RAW_DATA_FILE)

        print(f"\nDataset: {RAW_DATA_FILE.name}")
        print(f"File size: {RAW_DATA_FILE.stat().st_size:,} bytes")
        print(f"Total records: {len(dataframe):,}")
        print(f"Total columns: {len(dataframe.columns)}")
        print(f"SHA-256: {fingerprint}")

        print("\nDATA TYPES")
        print("-" * 72)
        print(dataframe.dtypes.to_string())

        print("\nSTRUCTURAL SUMMARY")
        print("-" * 72)
        print(f"Missing values: {dataframe.isna().sum().sum():,}")
        print(f"Exact duplicate rows: {dataframe.duplicated().sum():,}")
        print(f"Duplicate Row IDs: {dataframe['Row ID'].duplicated().sum():,}")
        print(f"Unique orders: {dataframe['Order ID'].nunique():,}")

        print("\n" + "=" * 72)
        print("DATASET INGESTION: PASS")
        print("=" * 72)

        return 0

    except (DataIngestionError, OSError) as exc:
        logging.error("Dataset verification failed: %s", exc)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
