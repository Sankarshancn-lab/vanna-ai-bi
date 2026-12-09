"""Build and audit the production Superstore database."""

import json
import logging
import sys
from time import perf_counter

from config.settings import DATABASE_FILE, REPORTS_DIR
from src.database_manager import build_production_database

REPORT_FILE = REPORTS_DIR / "database_integrity_report.json"


def main() -> int:
    """Execute the production database build."""
    logging.basicConfig(
        level=logging.INFO,
        format="%(levelname)s | %(message)s",
    )

    logger = logging.getLogger(__name__)
    start_time = perf_counter()

    print("=" * 76)
    print("SUPERSTORE PRODUCTION DATABASE ENGINEERING")
    print("=" * 76)

    try:
        report = build_production_database()

        REPORT_FILE.parent.mkdir(
            parents=True,
            exist_ok=True,
        )

        REPORT_FILE.write_text(
            json.dumps(
                report,
                indent=4,
                ensure_ascii=False,
                allow_nan=False,
            ),
            encoding="utf-8",
        )

        metrics = report["business_metrics"]
        reconciliation = report["reconciliation"]

        print("\nDATABASE SUMMARY")
        print("-" * 76)

        print(f"Engine:              {report['database_engine']}")
        print(f"SQLite version:      {report['sqlite_version']}")
        print(f"Table:               {report['table_name']}")
        print(f"Records:             {metrics['records']:,}")
        print(f"Columns:             {metrics['columns']}")
        print(f"Indexes:             {report['index_count']}")

        print("\nBUSINESS METRICS")
        print("-" * 76)

        print(f"Revenue:             {metrics['total_revenue']:,.4f}")
        print(f"Profit:              {metrics['total_profit']:,.4f}")
        print(f"Profit margin:       {metrics['profit_margin_percentage']:.4f}%")
        print(f"Orders:              {metrics['unique_orders']:,}")
        print(f"Customers:           {metrics['unique_customers']:,}")
        print(f"Products:            {metrics['unique_products']:,}")
        print(f"Quantity:            {metrics['total_quantity']:,}")

        print("\nINTEGRITY VERIFICATION")
        print("-" * 76)

        print(f"SQLite integrity:    {report['integrity_check']}")
        print(f"Schema verification: {report['schema_check']}")
        print(f"Primary key:         {report['primary_key_check']}")
        print(f"Record integrity:    {report['record_level_integrity']}")

        print(
            "KPI reconciliation:  "
            f"{reconciliation['passed_checks']}/"
            f"{reconciliation['total_checks']}"
        )

        print("\nGENERATED ARTIFACTS")
        print("-" * 76)

        print(f"Database: {DATABASE_FILE}")
        print(f"Size:     {report['database_size_bytes']:,} bytes")
        print(f"Report:   {REPORT_FILE}")

        print(f"\nExecution time: {perf_counter() - start_time:.3f}s")

        print("=" * 76)
        print("PRODUCTION DATABASE ENGINEERING: PASS")
        print("=" * 76)

        return 0

    except Exception:
        logger.exception("Production database build failed.")
        return 1


if __name__ == "__main__":
    sys.exit(main())
