"""Automated tests for statistical and business data profiling."""

import json

import pandas as pd
import pytest

from src.data_profiling import (
    calculate_business_kpis,
    generate_data_profile,
    profile_business_dimension,
    profile_categorical,
    profile_columns,
    profile_dates,
    profile_numeric,
    profile_structure,
    safe_divide,
)


def test_safe_divide() -> None:
    """Verify ordinary division and zero-denominator handling."""
    assert safe_divide(10, 2) == 5.0
    assert safe_divide(10, 0) == 0.0


def test_profile_structure(
    business_dataframe: pd.DataFrame,
) -> None:
    """Verify structural dataset statistics."""
    result = profile_structure(business_dataframe)

    assert result["total_rows"] == 3
    assert result["total_columns"] == 21
    assert result["missing_values"] == 0
    assert result["duplicate_rows"] == 0
    assert result["duplicate_row_ids"] == 0
    assert result["memory_usage_mb"] > 0


def test_profile_columns(
    business_dataframe: pd.DataFrame,
) -> None:
    """Verify column completeness and cardinality."""
    result = profile_columns(business_dataframe)

    assert len(result) == 21

    columns = {record["column"]: record for record in result}

    assert columns["Order ID"]["unique_values"] == 2
    assert columns["Row ID"]["unique_values"] == 3
    assert columns["Sales"]["missing_count"] == 0


def test_profile_numeric(
    business_dataframe: pd.DataFrame,
) -> None:
    """Verify numerical descriptive statistics."""
    result = profile_numeric(business_dataframe)

    assert result["Sales"]["minimum"] == 100.0
    assert result["Sales"]["maximum"] == 300.0
    assert result["Sales"]["mean"] == 200.0
    assert result["Sales"]["median"] == 200.0
    assert result["Sales"]["valid_count"] == 3
    assert result["Profit"]["negative_count"] == 1
    assert result["Discount"]["zero_count"] == 1


def test_profile_invalid_numeric_values(
    business_dataframe: pd.DataFrame,
) -> None:
    """Exclude non-finite values from numerical statistics."""
    dataframe = business_dataframe.copy()
    dataframe.loc[0, "Sales"] = float("inf")

    result = profile_numeric(dataframe)

    assert result["Sales"]["valid_count"] == 2
    assert result["Sales"]["invalid_or_missing_count"] == 1


def test_profile_all_invalid_numeric_values(
    business_dataframe: pd.DataFrame,
) -> None:
    """Handle a numerical column without valid observations."""
    dataframe = business_dataframe.copy()
    dataframe["Sales"] = float("nan")

    result = profile_numeric(dataframe)

    assert result["Sales"]["valid_count"] == 0
    assert result["Sales"]["invalid_or_missing_count"] == 3


def test_profile_categorical(
    business_dataframe: pd.DataFrame,
) -> None:
    """Verify categorical frequency calculations."""
    result = profile_categorical(business_dataframe)

    assert result["Region"]["unique_values"] == 2
    assert result["Region"]["most_frequent"] == "East"
    assert result["Region"]["top_10_frequencies"]["East"] == 2


def test_profile_dates(
    business_dataframe: pd.DataFrame,
) -> None:
    """Verify date ranges and shipping duration."""
    result = profile_dates(business_dataframe)

    assert result["earliest_order_date"] == "2024-01-01"
    assert result["latest_order_date"] == "2024-01-05"
    assert result["latest_ship_date"] == "2024-01-07"
    assert result["invalid_or_missing_order_dates"] == 0
    assert result["negative_shipping_duration_count"] == 0
    assert result["average_shipping_days"] == pytest.approx(2.6667)
    assert result["maximum_shipping_days"] == 3


def test_profile_invalid_dates(
    business_dataframe: pd.DataFrame,
) -> None:
    """Detect malformed order dates."""
    dataframe = business_dataframe.copy()
    dataframe.loc[0, "Order Date"] = "invalid-date"

    result = profile_dates(dataframe)

    assert result["invalid_or_missing_order_dates"] == 1


def test_profile_negative_shipping_duration(
    business_dataframe: pd.DataFrame,
) -> None:
    """Detect shipping dates preceding order dates."""
    dataframe = business_dataframe.copy()
    dataframe.loc[0, "Ship Date"] = "12/31/2023"

    result = profile_dates(dataframe)

    assert result["negative_shipping_duration_count"] == 1


def test_business_kpis(
    business_dataframe: pd.DataFrame,
) -> None:
    """Verify business KPIs against independently calculated values."""
    result = calculate_business_kpis(business_dataframe)

    assert result["total_revenue"] == 600.0
    assert result["total_profit"] == 70.0
    assert result["total_orders"] == 2
    assert result["total_customers"] == 2
    assert result["total_products"] == 2
    assert result["total_line_items"] == 3
    assert result["total_quantity_sold"] == 6
    assert result["average_order_value"] == 300.0
    assert result["average_profit_per_order"] == 35.0
    assert result["average_revenue_per_customer"] == 300.0
    assert result["average_line_items_per_order"] == 1.5
    assert result["average_discount_percentage"] == 10.0
    assert result["loss_making_line_items"] == 1
    assert result["total_negative_profit"] == -10.0

    assert result["profit_margin_percentage"] == pytest.approx(11.6667)

    assert result["loss_making_line_item_percentage"] == pytest.approx(33.3333)


def test_business_kpis_reject_invalid_values(
    business_dataframe: pd.DataFrame,
) -> None:
    """Reject invalid numerical values in financial calculations."""
    dataframe = business_dataframe.copy()
    dataframe.loc[0, "Sales"] = float("inf")

    with pytest.raises(ValueError, match="finite"):
        calculate_business_kpis(dataframe)


def test_business_dimension(
    business_dataframe: pd.DataFrame,
) -> None:
    """Verify regional revenue and profit aggregation."""
    result = profile_business_dimension(
        business_dataframe,
        "Region",
    )

    regions = {record["dimension"]: record for record in result}

    assert regions["East"]["revenue"] == 300.0
    assert regions["East"]["profit"] == 10.0
    assert regions["East"]["unique_orders"] == 1
    assert regions["East"]["line_items"] == 2

    assert regions["West"]["revenue"] == 300.0
    assert regions["West"]["profit"] == 60.0

    assert sum(record["revenue"] for record in result) == 600.0


def test_unknown_business_dimension(
    business_dataframe: pd.DataFrame,
) -> None:
    """Reject unknown aggregation dimensions."""
    with pytest.raises(
        ValueError,
        match="Unknown business dimension",
    ):
        profile_business_dimension(
            business_dataframe,
            "Unknown",
        )


def test_complete_data_profile(
    business_dataframe: pd.DataFrame,
) -> None:
    """Verify the complete profiling workflow."""
    result = generate_data_profile(business_dataframe)

    expected_sections = {
        "structure",
        "columns",
        "numerical_analysis",
        "categorical_analysis",
        "temporal_analysis",
        "business_kpis",
        "business_dimensions",
    }

    assert set(result) == expected_sections
    assert len(result["business_dimensions"]) == 5


def test_profile_json_serialization(
    business_dataframe: pd.DataFrame,
) -> None:
    """Ensure the profile supports strict JSON serialization."""
    result = generate_data_profile(business_dataframe)

    serialized = json.dumps(
        result,
        allow_nan=False,
    )

    restored = json.loads(serialized)

    assert restored["business_kpis"]["total_revenue"] == 600.0


def test_profiling_preserves_original_data(
    business_dataframe: pd.DataFrame,
) -> None:
    """Ensure profiling does not modify source records."""
    original = business_dataframe.copy(deep=True)

    generate_data_profile(business_dataframe)

    pd.testing.assert_frame_equal(
        business_dataframe,
        original,
    )
