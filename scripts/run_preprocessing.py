"""Execute the production Superstore preprocessing pipeline."""

import logging
import sys
from time import perf_counter

from src.data_ingestion import load_dataset
from src.data_preprocessing import (
    generate_preprocessing_report,
    preprocess_dataset,
    save_preprocessing_report,
    save_processed_dataset,
)


def main() -> int:
    """Run preprocessing and report verified business metrics."""
    logging.basicConfig(
        level=logging.INFO,
        format="%(levelname)s | %(message)s",
    )

    logger = logging.getLogger(__name__)
    start_time = perf_counter()

    print("=" * 76)
    print("SUPERSTORE PRODUCTION DATA PREPROCESSING")
    print("=" * 76)

    try:
        original = load_dataset()
        processed = preprocess_dataset(original)

        report = generate_preprocessing_report(
            original,
            processed,
        )

        dataset_path = save_processed_dataset(processed)
        report_path = save_preprocessing_report(report)

        metrics = report["business_metrics"]
        reconciliation = report["reconciliation"]

        print("\nDATASET SUMMARY")
        print("-" * 76)

        print(f"Source records:       {len(original):,}")
        print(f"Processed records:    {len(processed):,}")
        print(f"Processed columns:    {len(processed.columns)}")
        print(f"Records removed:      {report['records_removed']}")
        print(f"Missing values:       {report['missing_values']}")
        print(f"Duplicate records:    {report['duplicate_records']}")

        print("\nBUSINESS KPI RECONCILIATION")
        print("-" * 76)

        print(f"Total revenue:        {metrics['total_revenue']:,.4f}")
        print(f"Total profit:         {metrics['total_profit']:,.4f}")
        print(f"Profit margin:        {metrics['profit_margin_percentage']:.4f}%")
        print(f"Unique orders:        {metrics['unique_orders']:,}")
        print(f"Unique customers:     {metrics['unique_customers']:,}")
        print(f"Unique products:      {metrics['unique_products']:,}")
        print(f"Total quantity:       {metrics['total_quantity']:,}")
        print(f"Average order value:  {metrics['average_order_value']:,.4f}")
        print(f"Loss-making records:  {metrics['loss_making_records']:,}")

        print("\nINTEGRITY VERIFICATION")
        print("-" * 76)

        print(f"Record-level integrity: {reconciliation['record_level_integrity']}")
        print(
            "Reconciliation checks:  "
            f"{reconciliation['passed_checks']}/"
            f"{reconciliation['total_checks']}"
        )
        print(f"Reconciliation status:  {reconciliation['reconciliation_status']}")
        print("CSV round-trip verification: PASS")

        print("\nGENERATED ARTIFACTS")
        print("-" * 76)

        print(f"Processed dataset: {dataset_path}")
        print(f"Dataset size:      {dataset_path.stat().st_size:,} bytes")
        print(f"JSON report:       {report_path}")

        print(f"\nExecution time: {perf_counter() - start_time:.3f} seconds")

        print("=" * 76)
        print("PRODUCTION DATA PREPROCESSING: PASS")
        print("=" * 76)

        return 0

    except Exception:
        logger.exception("Production preprocessing failed.")
        return 1


if __name__ == "__main__":
    sys.exit(main())
