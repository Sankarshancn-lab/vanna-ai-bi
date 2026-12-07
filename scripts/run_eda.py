"""Execute the Superstore exploratory data analysis workflow."""

import logging

from src.data_ingestion import DataIngestionError, load_dataset
from src.data_validation import DataValidationError
from src.eda_visualizations import generate_all_visualizations


def main() -> int:
    """Generate and verify interactive business visualizations."""
    logging.basicConfig(
        level=logging.INFO,
        format="%(levelname)s | %(message)s",
    )

    print("=" * 85)
    print("SUPERSTORE BUSINESS INTELLIGENCE - ADVANCED EDA")
    print("=" * 85)

    try:
        dataframe = load_dataset()

        generated_files = generate_all_visualizations(dataframe)

        print("\nGENERATED VISUALIZATIONS")
        print("-" * 85)

        total_size = 0

        for index, file_path in enumerate(
            generated_files,
            start=1,
        ):
            if not file_path.is_file():
                raise OSError(f"Visualization not found: {file_path}")

            file_size = file_path.stat().st_size

            if file_size == 0:
                raise OSError(f"Visualization is empty: {file_path}")

            total_size += file_size

            print(f"{index:02d}. {file_path.name:50}{file_size / (1024**2):8.2f} MB")

        print("\n" + "=" * 85)
        print(f"Total visualizations: {len(generated_files)}")
        print(f"Total output size: {total_size / (1024**2):.2f} MB")
        print("ADVANCED EDA: PASS")
        print("=" * 85)

        return 0

    except (
        DataIngestionError,
        DataValidationError,
        ValueError,
        TypeError,
        OSError,
    ) as exc:
        logging.error("EDA generation failed: %s", exc)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
