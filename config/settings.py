"""Centralized configuration for the Vanna AI BI application."""

from pathlib import Path
from typing import Final

# Project root
PROJECT_ROOT: Final[Path] = Path(__file__).resolve().parents[1]

# Data directories
DATA_DIR: Final[Path] = PROJECT_ROOT / "data"
RAW_DATA_DIR: Final[Path] = DATA_DIR / "raw"
PROCESSED_DATA_DIR: Final[Path] = DATA_DIR / "processed"

# Dataset configuration
RAW_DATA_FILE: Final[Path] = RAW_DATA_DIR / "Sample - Superstore.csv"
DATASET_ENCODING: Final[str] = "cp1252"

# Database configuration
DATABASE_DIR: Final[Path] = PROJECT_ROOT / "database"
DATABASE_FILE: Final[Path] = DATABASE_DIR / "superstore.db"

# Training and evaluation directories
TRAINING_DIR: Final[Path] = PROJECT_ROOT / "training"
EVALUATION_DIR: Final[Path] = PROJECT_ROOT / "evaluation"

# Reporting directories
REPORTS_DIR: Final[Path] = PROJECT_ROOT / "reports"
FIGURES_DIR: Final[Path] = REPORTS_DIR / "figures"

# Application metadata
APP_NAME: Final[str] = "Superstore Intelligence"
APP_VERSION: Final[str] = "0.1.0"

# Expected source dataset schema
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
