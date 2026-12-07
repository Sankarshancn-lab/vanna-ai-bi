"""Automated tests for Superstore business data validation."""

import pandas as pd
import pytest

from src.data_validation import (
    DataValidationError,
    enforce_business_validation,
    validate_business_data,
)


def get_check(
    result: dict,
    check_name: str,
) -> dict:
    """Retrieve an individual business validation result."""
    return next(check for check in result["checks"] if check["check"] == check_name)


def test_valid_business_dataset(
    business_dataframe: pd.DataFrame,
) -> None:
    """Accept a dataset satisfying all business rules."""
    result = validate_business_data(business_dataframe)

    assert result["total_checks"] == 17
    assert result["passed_checks"] == 17
    assert result["failed_checks"] == 0
    assert result["validation_status"] == "PASS"


@pytest.mark.parametrize(
    ("column", "invalid_value", "check_name"),
    [
        ("Sales", -100.0, "positive_sales"),
        ("Sales", 0.0, "positive_sales"),
        ("Sales", float("inf"), "finite_numeric_values"),
        ("Profit", float("nan"), "finite_numeric_values"),
        ("Quantity", 0, "positive_integer_quantity"),
        ("Quantity", -2, "positive_integer_quantity"),
        ("Discount", -0.1, "valid_discount_range"),
        ("Discount", 1.1, "valid_discount_range"),
        ("Order Date", "invalid-date", "valid_order_dates"),
        ("Ship Date", "invalid-date", "valid_ship_dates"),
        ("Ship Date", "12/31/2023", "valid_shipping_sequence"),
        ("Row ID", 0, "positive_integer_row_ids"),
        ("Row ID", -1, "positive_integer_row_ids"),
        ("Order ID", "", "valid_order_id"),
        ("Customer ID", " ", "valid_customer_id"),
        ("Product ID", "", "valid_product_id"),
        ("Product Name", "", "nonblank_text_fields"),
        ("City", None, "missing_values"),
    ],
)
def test_invalid_business_values(
    business_dataframe: pd.DataFrame,
    column: str,
    invalid_value: object,
    check_name: str,
) -> None:
    """Verify detection of deliberately invalid business values."""
    dataframe = business_dataframe.copy()
    dataframe.loc[0, column] = invalid_value

    result = validate_business_data(dataframe)
    check = get_check(result, check_name)

    assert result["validation_status"] == "FAIL"
    assert check["status"] == "FAIL"
    assert check["invalid_count"] >= 1


def test_fractional_quantity(
    business_dataframe: pd.DataFrame,
) -> None:
    """Reject fractional product quantities."""
    dataframe = business_dataframe.copy()
    dataframe["Quantity"] = dataframe["Quantity"].astype(float)
    dataframe.loc[0, "Quantity"] = 1.5

    result = validate_business_data(dataframe)

    check = get_check(
        result,
        "positive_integer_quantity",
    )

    assert check["status"] == "FAIL"
    assert check["invalid_count"] == 1


def test_duplicate_records(
    business_dataframe: pd.DataFrame,
) -> None:
    """Detect exact duplicate transaction records."""
    dataframe = pd.concat(
        [
            business_dataframe,
            business_dataframe.iloc[[0]],
        ],
        ignore_index=True,
    )

    result = validate_business_data(dataframe)

    assert (
        get_check(
            result,
            "duplicate_records",
        )["invalid_count"]
        == 1
    )


def test_duplicate_row_ids(
    business_dataframe: pd.DataFrame,
) -> None:
    """Detect duplicate primary identifiers."""
    dataframe = business_dataframe.copy()
    dataframe.loc[1, "Row ID"] = 1

    result = validate_business_data(dataframe)

    assert (
        get_check(
            result,
            "duplicate_row_ids",
        )["invalid_count"]
        == 1
    )


def test_order_level_consistency(
    business_dataframe: pd.DataFrame,
) -> None:
    """Detect conflicting customer details within an order."""
    dataframe = business_dataframe.copy()
    dataframe.loc[1, "Customer ID"] = "CUS-999"

    result = validate_business_data(dataframe)

    check = get_check(
        result,
        "order_level_consistency",
    )

    assert check["status"] == "FAIL"
    assert check["invalid_count"] == 1
    assert check["unit"] == "orders"


def test_negative_profit_is_valid(
    business_dataframe: pd.DataFrame,
) -> None:
    """Preserve legitimate loss-making transactions."""
    dataframe = business_dataframe.copy()
    dataframe.loc[0, "Profit"] = -500.0

    result = validate_business_data(dataframe)

    assert result["validation_status"] == "PASS"


def test_discount_boundary_values(
    business_dataframe: pd.DataFrame,
) -> None:
    """Accept discounts at the permitted boundaries."""
    dataframe = business_dataframe.copy()
    dataframe.loc[0, "Discount"] = 0.0
    dataframe.loc[1, "Discount"] = 1.0

    result = validate_business_data(dataframe)

    assert (
        get_check(
            result,
            "valid_discount_range",
        )["status"]
        == "PASS"
    )


def test_same_day_shipping(
    business_dataframe: pd.DataFrame,
) -> None:
    """Accept shipping on the order date."""
    dataframe = business_dataframe.copy()

    mask = dataframe["Order ID"] == "ORD-001"

    dataframe.loc[mask, "Ship Date"] = dataframe.loc[
        mask,
        "Order Date",
    ]

    result = validate_business_data(dataframe)

    assert result["validation_status"] == "PASS"


def test_enforce_valid_business_data(
    business_dataframe: pd.DataFrame,
) -> None:
    """Allow valid datasets through mandatory validation."""
    result = enforce_business_validation(business_dataframe)

    assert result["validation_status"] == "PASS"


def test_enforce_invalid_business_data(
    business_dataframe: pd.DataFrame,
) -> None:
    """Prevent invalid datasets from entering later pipeline stages."""
    dataframe = business_dataframe.copy()
    dataframe.loc[0, "Discount"] = 2.0

    with pytest.raises(
        DataValidationError,
        match="valid_discount_range",
    ):
        enforce_business_validation(dataframe)


def test_validation_preserves_original_data(
    business_dataframe: pd.DataFrame,
) -> None:
    """Ensure validation does not modify source records."""
    original = business_dataframe.copy(deep=True)

    validate_business_data(business_dataframe)

    pd.testing.assert_frame_equal(
        business_dataframe,
        original,
    )
