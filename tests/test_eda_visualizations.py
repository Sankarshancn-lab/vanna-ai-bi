"""Automated tests for business intelligence visualizations."""

from pathlib import Path

import numpy as np
import pandas as pd
import plotly.graph_objects as go
import pytest

from src.data_ingestion import load_dataset
from src.data_validation import DataValidationError
from src.eda_visualizations import (
    create_discount_analysis,
    create_kpi_dashboard,
    create_monthly_trends,
    create_product_pareto,
    create_product_treemap,
    create_profit_waterfall,
    create_regional_heatmap,
    create_shipping_distribution,
    generate_all_visualizations,
    prepare_visualization_data,
)


@pytest.fixture(scope="module")
def raw_data() -> pd.DataFrame:
    """Load the original Superstore dataset once."""
    return load_dataset()


@pytest.fixture(scope="module")
def prepared_data(raw_data: pd.DataFrame) -> pd.DataFrame:
    """Prepare validated data for visualization tests."""
    return prepare_visualization_data(raw_data)


# ============================================================
# DATA PREPARATION TESTS
# ============================================================


def test_preparation_preserves_original_data(
    raw_data: pd.DataFrame,
) -> None:
    """Ensure visualization preparation does not mutate input data."""
    original = raw_data.copy(deep=True)

    prepare_visualization_data(raw_data)

    pd.testing.assert_frame_equal(raw_data, original)


def test_preparation_preserves_record_count(
    raw_data: pd.DataFrame,
    prepared_data: pd.DataFrame,
) -> None:
    """Ensure no records are removed during preparation."""
    assert len(prepared_data) == len(raw_data)


def test_preparation_creates_required_columns(
    prepared_data: pd.DataFrame,
) -> None:
    """Verify all visualization-specific columns exist."""
    required_columns = {
        "Order Month",
        "Shipping Days",
        "Discount Percentage",
        "Profit Margin Percentage",
    }

    assert required_columns.issubset(prepared_data.columns)


def test_date_conversion(
    prepared_data: pd.DataFrame,
) -> None:
    """Verify order and shipping dates are converted correctly."""
    assert pd.api.types.is_datetime64_any_dtype(prepared_data["Order Date"])

    assert pd.api.types.is_datetime64_any_dtype(prepared_data["Ship Date"])


def test_order_month_calculation(
    prepared_data: pd.DataFrame,
) -> None:
    """Verify order months represent the first day of each month."""
    expected = prepared_data["Order Date"].dt.to_period("M").dt.to_timestamp()

    pd.testing.assert_series_equal(
        prepared_data["Order Month"],
        expected,
        check_names=False,
    )


def test_shipping_duration_calculation(
    prepared_data: pd.DataFrame,
) -> None:
    """Verify shipping duration calculations."""
    expected = (prepared_data["Ship Date"] - prepared_data["Order Date"]).dt.days

    pd.testing.assert_series_equal(
        prepared_data["Shipping Days"],
        expected,
        check_names=False,
    )

    assert prepared_data["Shipping Days"].min() >= 0


def test_discount_percentage_calculation(
    prepared_data: pd.DataFrame,
) -> None:
    """Verify fractional discounts become percentages."""
    expected = prepared_data["Discount"] * 100

    np.testing.assert_allclose(
        prepared_data["Discount Percentage"],
        expected,
    )


def test_profit_margin_calculation(
    prepared_data: pd.DataFrame,
) -> None:
    """Verify order-line profit margin calculations."""
    expected = prepared_data["Profit"] / prepared_data["Sales"] * 100

    np.testing.assert_allclose(
        prepared_data["Profit Margin Percentage"],
        expected,
    )


def test_invalid_data_is_rejected(
    raw_data: pd.DataFrame,
) -> None:
    """Ensure invalid business data cannot generate reports."""
    invalid_data = raw_data.copy(deep=True)

    invalid_data.loc[invalid_data.index[0], "Sales"] = -100.0

    with pytest.raises(DataValidationError):
        prepare_visualization_data(invalid_data)


# ============================================================
# FIGURE GENERATION TESTS
# ============================================================


@pytest.mark.parametrize(
    "builder",
    [
        create_kpi_dashboard,
        create_monthly_trends,
        create_product_treemap,
        create_regional_heatmap,
        create_discount_analysis,
        create_profit_waterfall,
        create_shipping_distribution,
        create_product_pareto,
    ],
    ids=[
        "kpi_dashboard",
        "monthly_trends",
        "product_treemap",
        "regional_heatmap",
        "discount_analysis",
        "profit_waterfall",
        "shipping_distribution",
        "product_pareto",
    ],
)
def test_chart_builders_return_valid_figures(
    builder,
    prepared_data: pd.DataFrame,
) -> None:
    """Ensure every chart builder produces a nonempty Plotly figure."""
    figure = builder(prepared_data)

    assert isinstance(figure, go.Figure)
    assert len(figure.data) > 0
    assert figure.layout.title.text


# ============================================================
# EXECUTIVE KPI DASHBOARD TESTS
# ============================================================


def test_dashboard_contains_six_kpis(
    prepared_data: pd.DataFrame,
) -> None:
    """Verify all six executive indicators are present."""
    figure = create_kpi_dashboard(prepared_data)

    assert len(figure.data) == 6

    assert all(trace.type == "indicator" for trace in figure.data)


def test_dashboard_kpi_accuracy(
    prepared_data: pd.DataFrame,
) -> None:
    """Compare displayed KPIs against independent calculations."""
    figure = create_kpi_dashboard(prepared_data)

    revenue = float(prepared_data["Sales"].sum())
    profit = float(prepared_data["Profit"].sum())

    orders = prepared_data["Order ID"].nunique()
    customers = prepared_data["Customer ID"].nunique()

    expected = [
        revenue,
        profit,
        profit / revenue * 100,
        orders,
        customers,
        revenue / orders,
    ]

    actual = [float(trace.value) for trace in figure.data]

    np.testing.assert_allclose(
        actual,
        expected,
        rtol=0,
        atol=0.0001,
    )


# ============================================================
# MONTHLY TREND TESTS
# ============================================================


def test_monthly_revenue_reconciliation(
    prepared_data: pd.DataFrame,
) -> None:
    """Ensure monthly revenue reconciles with total revenue."""
    figure = create_monthly_trends(prepared_data)

    actual = float(np.sum(figure.data[0].y))
    expected = float(prepared_data["Sales"].sum())

    assert actual == pytest.approx(expected, abs=0.0001)


def test_monthly_profit_reconciliation(
    prepared_data: pd.DataFrame,
) -> None:
    """Ensure monthly profit reconciles with total profit."""
    figure = create_monthly_trends(prepared_data)

    actual = float(np.sum(figure.data[2].y))
    expected = float(prepared_data["Profit"].sum())

    assert actual == pytest.approx(expected, abs=0.0001)


def test_monthly_rolling_average(
    prepared_data: pd.DataFrame,
) -> None:
    """Verify the trailing three-month rolling average."""
    figure = create_monthly_trends(prepared_data)

    revenue = np.asarray(
        figure.data[0].y,
        dtype=float,
    )

    expected = [
        np.mean(revenue[max(0, index - 2) : index + 1]) for index in range(len(revenue))
    ]

    np.testing.assert_allclose(
        figure.data[1].y,
        expected,
    )


# ============================================================
# PRODUCT TREEMAP TESTS
# ============================================================


def test_treemap_revenue_reconciliation(
    prepared_data: pd.DataFrame,
) -> None:
    """Verify root-level treemap revenue matches total sales."""
    figure = create_product_treemap(prepared_data)

    trace = figure.data[0]

    root_index = list(trace.parents).index("")

    expected = float(prepared_data["Sales"].sum())

    assert float(trace.values[root_index]) == pytest.approx(
        expected,
        abs=0.0001,
    )


# ============================================================
# REGIONAL HEATMAP TESTS
# ============================================================


def test_heatmap_margin_accuracy(
    prepared_data: pd.DataFrame,
) -> None:
    """Verify every displayed regional and segment profit margin."""
    figure = create_regional_heatmap(prepared_data)

    trace = figure.data[0]

    regions = list(trace.y)
    segments = list(trace.x)

    for row_index, region in enumerate(regions):
        for column_index, segment in enumerate(segments):
            subset = prepared_data.loc[
                (prepared_data["Region"] == region)
                & (prepared_data["Segment"] == segment)
            ]

            expected = subset["Profit"].sum() / subset["Sales"].sum() * 100

            actual = float(trace.z[row_index][column_index])

            assert actual == pytest.approx(
                expected,
                abs=0.0001,
            )


# ============================================================
# DISCOUNT ANALYSIS TESTS
# ============================================================


def test_discount_chart_preserves_observations(
    prepared_data: pd.DataFrame,
) -> None:
    """Verify every order-line observation is represented."""
    figure = create_discount_analysis(prepared_data)

    observation_count = sum(len(trace.x) for trace in figure.data)

    assert observation_count == len(prepared_data)


def test_discount_chart_has_break_even_reference(
    prepared_data: pd.DataFrame,
) -> None:
    """Verify the break-even reference is located at zero profit."""
    figure = create_discount_analysis(prepared_data)

    assert any(shape.y0 == 0 and shape.y1 == 0 for shape in figure.layout.shapes)


# ============================================================
# WATERFALL TESTS
# ============================================================


def test_waterfall_individual_contributions(
    prepared_data: pd.DataFrame,
) -> None:
    """Verify every subcategory's individual profit contribution."""
    figure = create_profit_waterfall(prepared_data)

    trace = figure.data[0]

    expected = prepared_data.groupby("Sub-Category")["Profit"].sum()

    for index, label in enumerate(trace.x[:-1]):
        actual = float(trace.customdata[index][0])

        assert actual == pytest.approx(
            expected.loc[label],
            abs=0.0001,
        )


def test_waterfall_cumulative_contributions(
    prepared_data: pd.DataFrame,
) -> None:
    """Verify cumulative profit values used in waterfall tooltips."""
    figure = create_profit_waterfall(prepared_data)

    trace = figure.data[0]

    individual_values = np.asarray(
        trace.y[:-1],
        dtype=float,
    )

    expected = np.cumsum(individual_values)

    actual = [float(row[1]) for row in trace.customdata[:-1]]

    np.testing.assert_allclose(
        actual,
        expected,
        atol=0.0001,
    )


def test_waterfall_total_profit(
    prepared_data: pd.DataFrame,
) -> None:
    """Verify the final waterfall value equals total business profit."""
    figure = create_profit_waterfall(prepared_data)

    trace = figure.data[0]

    expected = float(prepared_data["Profit"].sum())
    actual = float(trace.customdata[-1][0])

    assert trace.measure[-1] == "total"

    assert actual == pytest.approx(
        expected,
        abs=0.0001,
    )


# ============================================================
# SHIPPING DISTRIBUTION TESTS
# ============================================================


def test_shipping_chart_uses_unique_orders(
    prepared_data: pd.DataFrame,
) -> None:
    """Ensure shipping analysis does not double-count orders."""
    figure = create_shipping_distribution(prepared_data)

    actual = sum(len(trace.y) for trace in figure.data)

    expected = prepared_data["Order ID"].nunique()

    assert actual == expected


def test_shipping_mode_distributions(
    prepared_data: pd.DataFrame,
) -> None:
    """Verify shipping durations independently for every mode."""
    figure = create_shipping_distribution(prepared_data)

    orders = prepared_data.drop_duplicates(
        subset=["Order ID"],
    )

    for trace in figure.data:
        expected = orders.loc[
            orders["Ship Mode"] == trace.name,
            "Shipping Days",
        ]

        np.testing.assert_array_equal(
            np.sort(np.asarray(trace.y)),
            np.sort(expected.to_numpy()),
        )


# ============================================================
# PARETO ANALYSIS TESTS
# ============================================================


def test_pareto_contains_all_unique_products(
    prepared_data: pd.DataFrame,
) -> None:
    """Verify every unique product is included in Pareto analysis."""
    figure = create_product_pareto(prepared_data)

    expected = prepared_data["Product ID"].nunique()

    assert len(figure.data[0].x) == expected


def test_pareto_cumulative_revenue(
    prepared_data: pd.DataFrame,
) -> None:
    """Verify the cumulative curve is monotonic and reaches 100%."""
    figure = create_product_pareto(prepared_data)

    values = np.asarray(
        figure.data[0].y,
        dtype=float,
    )

    assert np.all(np.diff(values) >= -1e-10)
    assert values[-1] == pytest.approx(100.0)


def test_pareto_threshold_accuracy(
    prepared_data: pd.DataFrame,
) -> None:
    """Verify the minimum product count reaching 80% of revenue."""
    figure = create_product_pareto(prepared_data)

    products = (
        prepared_data.groupby("Product ID")["Sales"].sum().sort_values(ascending=False)
    )

    cumulative = products.cumsum() / products.sum() * 100

    expected = int(np.flatnonzero(cumulative.to_numpy() >= 80)[0] + 1)

    chart_values = np.asarray(
        figure.data[0].y,
        dtype=float,
    )

    actual = int(np.flatnonzero(chart_values >= 80)[0] + 1)

    assert actual == expected

    assert any(
        shape.x0 == expected and shape.x1 == expected for shape in figure.layout.shapes
    )


# ============================================================
# HTML EXPORT INTEGRATION TEST
# ============================================================


def test_export_all_visualizations(
    raw_data: pd.DataFrame,
    tmp_path: Path,
) -> None:
    """Verify all eight interactive reports are exported successfully."""
    generated_files = generate_all_visualizations(
        raw_data,
        output_directory=tmp_path,
    )

    expected_files = {
        "01_executive_kpi_dashboard.html",
        "02_monthly_revenue_profit.html",
        "03_product_hierarchy_treemap.html",
        "04_regional_profitability_heatmap.html",
        "05_discount_profitability.html",
        "06_profit_contribution_waterfall.html",
        "07_shipping_duration_distribution.html",
        "08_product_revenue_pareto.html",
    }

    assert len(generated_files) == 8

    assert {path.name for path in generated_files} == expected_files

    for path in generated_files:
        assert path.exists()
        assert path.is_file()
        assert path.stat().st_size > 0

        content = path.read_text(encoding="utf-8")

        assert "<html" in content.lower()
        assert "Plotly.newPlot" in content
