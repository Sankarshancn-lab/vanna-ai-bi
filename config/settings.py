"""Centralized configuration for the Vanna AI BI application."""

from pathlib import Path
from typing import Final

# ============================================================
# PROJECT ROOT
# ============================================================

PROJECT_ROOT: Final[Path] = Path(__file__).resolve().parents[1]


# ============================================================
# DATA DIRECTORIES
# ============================================================

DATA_DIR: Final[Path] = PROJECT_ROOT / "data"
RAW_DATA_DIR: Final[Path] = DATA_DIR / "raw"
PROCESSED_DATA_DIR: Final[Path] = DATA_DIR / "processed"


# ============================================================
# RAW DATASET CONFIGURATION
# ============================================================

RAW_DATA_FILE: Final[Path] = RAW_DATA_DIR / "Sample - Superstore.csv"
DATASET_ENCODING: Final[str] = "cp1252"
SOURCE_DATE_FORMAT: Final[str] = "%m/%d/%Y"


# ============================================================
# PROCESSED DATASET CONFIGURATION
# ============================================================

PROCESSED_DATA_FILE: Final[Path] = PROCESSED_DATA_DIR / "superstore_cleaned.csv"
PROCESSED_DATA_ENCODING: Final[str] = "utf-8"
PROCESSED_DATE_FORMAT: Final[str] = "%Y-%m-%d"


# ============================================================
# DATABASE CONFIGURATION
# ============================================================

DATABASE_DIR: Final[Path] = PROJECT_ROOT / "database"
DATABASE_FILE: Final[Path] = DATABASE_DIR / "superstore.db"
ORDER_ITEMS_TABLE: Final[str] = "order_items"


# ============================================================
# TRAINING AND EVALUATION DIRECTORIES
# ============================================================

TRAINING_DIR: Final[Path] = PROJECT_ROOT / "training"
EVALUATION_DIR: Final[Path] = PROJECT_ROOT / "evaluation"


# ============================================================
# REPORTING DIRECTORIES AND FILES
# ============================================================

REPORTS_DIR: Final[Path] = PROJECT_ROOT / "reports"
FIGURES_DIR: Final[Path] = REPORTS_DIR / "figures"

PREPROCESSING_REPORT_FILE: Final[Path] = REPORTS_DIR / "preprocessing_report.json"


# ============================================================
# APPLICATION METADATA
# ============================================================

APP_NAME: Final[str] = "Superstore Intelligence"
APP_VERSION: Final[str] = "0.1.0"


# ============================================================
# EXPECTED SOURCE DATASET SCHEMA
# ============================================================

EXPECTED_COLUMNS: Final[tuple[str, ...]] = (
    "Row ID",
    "Order ID",
    "Order Date",
    "Ship Date",
    "Ship Mode",
    "Customer ID",
    "Customer Name",
    "Segment",
    "Country",
    "City",
    "State",
    "Postal Code",
    "Region",
    "Product ID",
    "Category",
    "Sub-Category",
    "Product Name",
    "Sales",
    "Quantity",
    "Discount",
    "Profit",
)


# ============================================================
# SOURCE-TO-DATABASE COLUMN MAPPING
# ============================================================

COLUMN_MAPPING: Final[dict[str, str]] = {
    "Row ID": "row_id",
    "Order ID": "order_id",
    "Order Date": "order_date",
    "Ship Date": "ship_date",
    "Ship Mode": "ship_mode",
    "Customer ID": "customer_id",
    "Customer Name": "customer_name",
    "Segment": "segment",
    "Country": "country",
    "City": "city",
    "State": "state",
    "Postal Code": "postal_code",
    "Region": "region",
    "Product ID": "product_id",
    "Category": "category",
    "Sub-Category": "sub_category",
    "Product Name": "product_name",
    "Sales": "sales",
    "Quantity": "quantity",
    "Discount": "discount",
    "Profit": "profit",
}


# ============================================================
# EXPECTED PROCESSED DATASET SCHEMA
# ============================================================

PROCESSED_COLUMNS: Final[tuple[str, ...]] = tuple(COLUMN_MAPPING.values())
