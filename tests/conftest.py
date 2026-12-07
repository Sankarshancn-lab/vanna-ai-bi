"""Shared fixtures for Superstore business intelligence tests."""

import pandas as pd
import pytest

from config.settings import EXPECTED_COLUMNS


@pytest.fixture
def business_dataframe() -> pd.DataFrame:
    """Create a small dataset with independently known business metrics."""
    base_record = {
        "Row ID": 1,
        "Order ID": "ORD-001",
        "Order Date": "01/01/2024",
        "Ship Date": "01/04/2024",
        "Ship Mode": "Standard Class",
        "Customer ID": "CUS-001",
        "Customer Name": "Test Customer One",
        "Segment": "Consumer",
        "Country": "United States",
        "City": "Boston",
        "State": "Massachusetts",
        "Postal Code": "02108",
        "Region": "East",
        "Product ID": "PROD-001",
        "Category": "Technology",
        "Sub-Category": "Phones",
        "Product Name": "Test Phone",
        "Sales": 100.0,
        "Quantity": 2,
        "Discount": 0.1,
        "Profit": 20.0,
    }

    second_record = {
        **base_record,
        "Row ID": 2,
        "Product ID": "PROD-002",
        "Category": "Furniture",
        "Sub-Category": "Chairs",
        "Product Name": "Test Chair",
        "Sales": 200.0,
        "Quantity": 3,
        "Discount": 0.2,
        "Profit": -10.0,
    }

    third_record = {
        **base_record,
        "Row ID": 3,
        "Order ID": "ORD-002",
        "Order Date": "01/05/2024",
        "Ship Date": "01/07/2024",
        "Customer ID": "CUS-002",
        "Customer Name": "Test Customer Two",
        "City": "Seattle",
        "State": "Washington",
        "Postal Code": "98101",
        "Region": "West",
        "Sales": 300.0,
        "Quantity": 1,
        "Discount": 0.0,
        "Profit": 60.0,
    }

    return pd.DataFrame(
        [base_record, second_record, third_record],
        columns=EXPECTED_COLUMNS,
    )
