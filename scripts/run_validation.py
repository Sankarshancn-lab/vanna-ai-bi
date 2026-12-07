"""Execute and export Superstore business validation results."""

import json
import logging

from config.settings import REPORTS_DIR
from src.data_ingestion import DataIngestionError, load_dataset
from src.data_validation import validate_business_data


def main() -> int:
    """Run business validation and generate a JSON report."""
    logging.basicConfig(
        level=logging.INFO,
        format="%(levelname)s | %(message)s",
    )

    print("=" * 90)
    print("SUPERSTORE BUSINESS DATA QUALITY VALIDATION")
    print("=" * 90)

    try:
        dataframe = load_dataset()
        result = validate_business_data(dataframe)

        REPORTS_DIR.mkdir(parents=True, exist_ok=True)

        output_path = REPORTS_DIR / "data_validation_report.json"

        output_path.write_text(
            json.dumps(
                result,
                indent=4,
                ensure_ascii=False,
                allow_nan=False,
            ),
            encoding="utf-8",
        )

        print(
            f"\n{'Validation Rule':40}{'Invalid Count':>15}{'Unit':>12}{'Status':>12}"
        )

        print("-" * 79)

        for check in result["checks"]:
            print(
                f"{check['check']:40}"
                f"{check['invalid_count']:>15,}"
                f"{check['unit']:>12}"
                f"{check['status']:>12}"
            )

        print("\n" + "=" * 90)
        print(f"Total checks:  {result['total_checks']}")
        print(f"Passed checks: {result['passed_checks']}")
        print(f"Failed checks: {result['failed_checks']}")
        print(f"Final status:  {result['validation_status']}")
        print(f"Report saved:  {output_path}")
        print("=" * 90)

        return 0 if result["failed_checks"] == 0 else 1

    except (DataIngestionError, ValueError, TypeError, OSError) as exc:
        logging.error("Business validation failed: %s", exc)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
