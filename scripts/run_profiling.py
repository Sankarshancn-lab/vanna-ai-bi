"""Execute comprehensive Superstore dataset profiling."""

import json
import logging

from config.settings import REPORTS_DIR
from src.data_ingestion import DataIngestionError, load_dataset
from src.data_profiling import generate_data_profile


def main() -> int:
    """Generate and export the dataset profile."""
    logging.basicConfig(
        level=logging.INFO,
        format="%(levelname)s | %(message)s",
    )

    print("=" * 76)
    print("SUPERSTORE BUSINESS INTELLIGENCE - DATA PROFILING")
    print("=" * 76)

    try:
        dataframe = load_dataset()
        profile = generate_data_profile(dataframe)

        REPORTS_DIR.mkdir(parents=True, exist_ok=True)

        output_path = REPORTS_DIR / "data_profiling_report.json"

        # Serialize before writing to avoid incomplete JSON files.
        serialized_profile = json.dumps(
            profile,
            indent=4,
            ensure_ascii=False,
            allow_nan=False,
        )

        output_path.write_text(
            serialized_profile,
            encoding="utf-8",
        )

        print("\n1. DATASET STRUCTURE")
        print("-" * 76)

        for key, value in profile["structure"].items():
            print(f"{key.replace('_', ' ').title():40}: {value:,}")

        print("\n2. BUSINESS PERFORMANCE KPIs")
        print("-" * 76)

        for key, value in profile["business_kpis"].items():
            label = key.replace("_", " ").title()

            if isinstance(value, float):
                print(f"{label:40}: {value:,.4f}")
            else:
                print(f"{label:40}: {value:,}")

        print("\n3. TEMPORAL ANALYSIS")
        print("-" * 76)

        for key, value in profile["temporal_analysis"].items():
            print(f"{key.replace('_', ' ').title():40}: {value}")

        print("\n4. NUMERICAL DATA PROFILE")
        print("-" * 76)

        for column, statistics in profile["numerical_analysis"].items():
            print(f"\n{column.upper()}")

            for key, value in statistics.items():
                label = key.replace("_", " ").title()

                if isinstance(value, float):
                    print(f"  {label:38}: {value:,.4f}")
                else:
                    print(f"  {label:38}: {value}")

        print("\n5. BUSINESS DIMENSION ANALYSIS")
        print("-" * 76)

        for dimension, records in profile["business_dimensions"].items():
            print(f"\n{dimension.upper()}")
            print(f"{'Group':25}{'Revenue':>15}{'Profit':>15}{'Margin %':>12}")
            print("-" * 67)

            for record in records:
                print(
                    f"{str(record['dimension']):25}"
                    f"{record['revenue']:>15,.2f}"
                    f"{record['profit']:>15,.2f}"
                    f"{record['profit_margin_percentage']:>12,.2f}"
                )

        print("\n" + "=" * 76)
        print("DATA PROFILING: PASS")
        print(f"Report saved: {output_path}")
        print("=" * 76)

        return 0

    except (DataIngestionError, ValueError, TypeError, OSError) as exc:
        logging.error("Data profiling failed: %s", exc)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
