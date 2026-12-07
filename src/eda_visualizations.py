"""Generate interactive business intelligence visualizations."""

import logging
from pathlib import Path

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
from plotly.subplots import make_subplots

from config.settings import FIGURES_DIR
from src.data_profiling import DATE_FORMAT, calculate_business_kpis
from src.data_validation import enforce_business_validation

logger = logging.getLogger(__name__)

COLOR_PALETTE = (
    "#2563EB",
    "#0D9488",
    "#7C3AED",
    "#F59E0B",
    "#DC2626",
    "#0891B2",
)

POSITIVE_COLOR = "#059669"
NEGATIVE_COLOR = "#DC2626"
PRIMARY_COLOR = "#2563EB"
TEXT_COLOR = "#1E293B"
GRID_COLOR = "#E2E8F0"


def apply_theme(
    figure: go.Figure,
    title: str,
    height: int = 650,
) -> go.Figure:
    """Apply consistent professional styling to a visualization."""
    figure.update_layout(
        template="plotly_white",
        title={
            "text": title,
            "x": 0.03,
            "xanchor": "left",
            "font": {"size": 24},
        },
        font={
            "family": "Arial",
            "size": 13,
            "color": TEXT_COLOR,
        },
        height=height,
        paper_bgcolor="#FFFFFF",
        plot_bgcolor="#FFFFFF",
        margin={"l": 75, "r": 55, "t": 100, "b": 75},
        hoverlabel={
            "bgcolor": "#FFFFFF",
            "font_size": 13,
        },
        colorway=list(COLOR_PALETTE),
        legend={
            "orientation": "h",
            "yanchor": "bottom",
            "y": 1.02,
            "xanchor": "right",
            "x": 1,
        },
    )

    figure.update_xaxes(
        gridcolor=GRID_COLOR,
        zerolinecolor=GRID_COLOR,
    )

    figure.update_yaxes(
        gridcolor=GRID_COLOR,
        zerolinecolor=GRID_COLOR,
    )

    return figure


def prepare_visualization_data(
    dataframe: pd.DataFrame,
) -> pd.DataFrame:
    """Validate and prepare a separate visualization dataset."""
    enforce_business_validation(dataframe)

    working = dataframe.copy(deep=True)

    working["Order Date"] = pd.to_datetime(
        working["Order Date"],
        format=DATE_FORMAT,
        errors="raise",
    )

    working["Ship Date"] = pd.to_datetime(
        working["Ship Date"],
        format=DATE_FORMAT,
        errors="raise",
    )

    working["Order Month"] = working["Order Date"].dt.to_period("M").dt.to_timestamp()

    working["Shipping Days"] = (working["Ship Date"] - working["Order Date"]).dt.days

    working["Discount Percentage"] = working["Discount"] * 100

    working["Profit Margin Percentage"] = (working["Profit"] / working["Sales"]) * 100

    return working


def create_kpi_dashboard(
    dataframe: pd.DataFrame,
) -> go.Figure:
    """Create an executive dashboard containing six business KPIs."""
    kpis = calculate_business_kpis(dataframe)

    metrics = (
        (
            "Total Revenue",
            kpis["total_revenue"],
            ",.2f",
            "",
            PRIMARY_COLOR,
        ),
        (
            "Total Profit",
            kpis["total_profit"],
            ",.2f",
            "",
            POSITIVE_COLOR,
        ),
        (
            "Profit Margin",
            kpis["profit_margin_percentage"],
            ".2f",
            "%",
            POSITIVE_COLOR,
        ),
        (
            "Total Orders",
            kpis["total_orders"],
            ",.0f",
            "",
            "#7C3AED",
        ),
        (
            "Unique Customers",
            kpis["total_customers"],
            ",.0f",
            "",
            "#0891B2",
        ),
        (
            "Average Order Value",
            kpis["average_order_value"],
            ",.2f",
            "",
            "#D97706",
        ),
    )

    figure = make_subplots(
        rows=2,
        cols=3,
        specs=[
            [{"type": "indicator"}] * 3,
            [{"type": "indicator"}] * 3,
        ],
        horizontal_spacing=0.08,
        vertical_spacing=0.20,
    )

    for index, metric in enumerate(metrics):
        label, value, value_format, suffix, color = metric

        figure.add_trace(
            go.Indicator(
                mode="number",
                value=value,
                title={
                    "text": label,
                    "font": {"size": 17},
                },
                number={
                    "valueformat": value_format,
                    "suffix": suffix,
                    "font": {
                        "size": 38,
                        "color": color,
                    },
                },
            ),
            row=index // 3 + 1,
            col=index % 3 + 1,
        )

    return apply_theme(
        figure,
        "Executive Business Performance Dashboard",
        height=600,
    )


def create_monthly_trends(
    dataframe: pd.DataFrame,
) -> go.Figure:
    """Visualize monthly revenue, rolling revenue and profit."""
    monthly = (
        dataframe.groupby("Order Month", as_index=False)
        .agg(
            Revenue=("Sales", "sum"),
            Profit=("Profit", "sum"),
            Orders=("Order ID", "nunique"),
        )
        .sort_values("Order Month")
    )

    monthly["Rolling Revenue"] = (
        monthly["Revenue"].rolling(window=3, min_periods=1).mean()
    )

    figure = make_subplots(
        rows=2,
        cols=1,
        shared_xaxes=True,
        vertical_spacing=0.12,
        subplot_titles=(
            "Monthly Revenue and Rolling Average",
            "Monthly Profit",
        ),
    )

    figure.add_trace(
        go.Scatter(
            x=monthly["Order Month"],
            y=monthly["Revenue"],
            mode="lines+markers",
            name="Revenue",
            line={"color": PRIMARY_COLOR, "width": 2.5},
            fill="tozeroy",
            fillcolor="rgba(37,99,235,0.08)",
            hovertemplate=("%{x|%b %Y}<br>Revenue: %{y:,.2f}<extra></extra>"),
        ),
        row=1,
        col=1,
    )

    figure.add_trace(
        go.Scatter(
            x=monthly["Order Month"],
            y=monthly["Rolling Revenue"],
            mode="lines",
            name="3-month rolling average",
            line={
                "color": "#D97706",
                "width": 3,
                "dash": "dash",
            },
        ),
        row=1,
        col=1,
    )

    figure.add_trace(
        go.Bar(
            x=monthly["Order Month"],
            y=monthly["Profit"],
            name="Profit",
            marker_color=[
                POSITIVE_COLOR if value >= 0 else NEGATIVE_COLOR
                for value in monthly["Profit"]
            ],
            hovertemplate=("%{x|%b %Y}<br>Profit: %{y:,.2f}<extra></extra>"),
        ),
        row=2,
        col=1,
    )

    figure.update_yaxes(
        title_text="Revenue",
        tickformat=",.0f",
        row=1,
        col=1,
    )

    figure.update_yaxes(
        title_text="Profit",
        tickformat=",.0f",
        row=2,
        col=1,
    )

    figure.update_xaxes(
        title_text="Order Month",
        row=2,
        col=1,
    )

    return apply_theme(
        figure,
        "Monthly Revenue and Profitability Trends",
        height=800,
    )


def create_product_treemap(
    dataframe: pd.DataFrame,
) -> go.Figure:
    """Visualize product hierarchy using revenue and profit margin."""
    grouped = dataframe.groupby(
        ["Category", "Sub-Category"],
        as_index=False,
    ).agg(
        Revenue=("Sales", "sum"),
        Profit=("Profit", "sum"),
        Quantity=("Quantity", "sum"),
    )

    grouped["Margin"] = (grouped["Profit"] / grouped["Revenue"]) * 100

    figure = px.treemap(
        grouped,
        path=[
            px.Constant("Superstore"),
            "Category",
            "Sub-Category",
        ],
        values="Revenue",
        color="Margin",
        color_continuous_scale="RdYlGn",
        color_continuous_midpoint=0,
        hover_data={
            "Revenue": ":,.2f",
            "Profit": ":,.2f",
            "Quantity": ":,.0f",
            "Margin": ":.2f",
        },
    )

    figure.update_traces(
        textinfo="label+value+percent parent",
        marker={"line": {"width": 2, "color": "white"}},
    )

    figure.update_coloraxes(colorbar_title="Profit margin (%)")

    return apply_theme(
        figure,
        "Product Revenue and Profitability Hierarchy",
        height=750,
    )


def create_regional_heatmap(
    dataframe: pd.DataFrame,
) -> go.Figure:
    """Compare regional profit margins across customer segments."""
    grouped = dataframe.groupby(
        ["Region", "Segment"],
        as_index=False,
    ).agg(
        Revenue=("Sales", "sum"),
        Profit=("Profit", "sum"),
    )

    grouped["Margin"] = (grouped["Profit"] / grouped["Revenue"]) * 100

    margins = grouped.pivot(
        index="Region",
        columns="Segment",
        values="Margin",
    )

    figure = px.imshow(
        margins,
        text_auto=".2f",
        aspect="auto",
        color_continuous_scale="RdYlGn",
        color_continuous_midpoint=0,
        labels={
            "x": "Customer Segment",
            "y": "Region",
            "color": "Profit Margin (%)",
        },
    )

    figure.update_traces(
        hovertemplate=(
            "Region: %{y}<br>Segment: %{x}<br>Profit margin: %{z:.2f}%<extra></extra>"
        )
    )

    return apply_theme(
        figure,
        "Regional and Customer Segment Profitability",
        height=550,
    )


def create_discount_analysis(
    dataframe: pd.DataFrame,
) -> go.Figure:
    """Analyze transaction profitability across discount levels."""
    figure = px.scatter(
        dataframe,
        x="Discount Percentage",
        y="Profit",
        color="Category",
        size="Sales",
        size_max=28,
        opacity=0.55,
        color_discrete_sequence=list(COLOR_PALETTE),
        hover_data={
            "Sub-Category": True,
            "Sales": ":,.2f",
            "Profit": ":,.2f",
            "Discount Percentage": ":.1f",
        },
        labels={
            "Discount Percentage": "Discount (%)",
            "Profit": "Transaction Profit",
        },
    )

    figure.add_hline(
        y=0,
        line_dash="dash",
        line_color=NEGATIVE_COLOR,
        annotation_text="Break-even",
        annotation_position="top right",
    )

    return apply_theme(
        figure,
        "Discount Effectiveness and Transaction Profitability",
        height=700,
    )


def create_profit_waterfall(
    dataframe: pd.DataFrame,
) -> go.Figure:
    """Show positive and negative subcategory profit contributions."""
    grouped = (
        dataframe.groupby("Sub-Category")["Profit"].sum().sort_values(ascending=False)
    )

    labels = grouped.index.tolist() + ["Total Profit"]
    values = grouped.tolist() + [0]

    figure = go.Figure(
        go.Waterfall(
            name="Profit contribution",
            orientation="v",
            measure=["relative"] * len(grouped) + ["total"],
            x=labels,
            y=values,
            connector={
                "line": {
                    "color": "#94A3B8",
                    "dash": "dot",
                }
            },
            increasing={"marker": {"color": POSITIVE_COLOR}},
            decreasing={"marker": {"color": NEGATIVE_COLOR}},
            totals={"marker": {"color": PRIMARY_COLOR}},
            hovertemplate=("%{x}<br>Profit contribution: %{y:,.2f}<extra></extra>"),
        )
    )

    figure.update_xaxes(tickangle=-40)
    figure.update_yaxes(title_text="Cumulative Profit")

    return apply_theme(
        figure,
        "Product Subcategory Profit Contribution Waterfall",
        height=750,
    )


def create_shipping_distribution(
    dataframe: pd.DataFrame,
) -> go.Figure:
    """Compare order-level shipping duration by shipping mode."""
    orders = dataframe.drop_duplicates(subset=["Order ID"]).copy()

    figure = px.violin(
        orders,
        x="Ship Mode",
        y="Shipping Days",
        color="Ship Mode",
        box=True,
        points=False,
        color_discrete_sequence=list(COLOR_PALETTE),
        category_orders={
            "Ship Mode": [
                "Same Day",
                "First Class",
                "Second Class",
                "Standard Class",
            ]
        },
        labels={
            "Shipping Days": "Shipping Duration (Days)",
            "Ship Mode": "Shipping Mode",
        },
    )

    figure.update_traces(
        meanline_visible=True,
        spanmode="hard",
    )

    figure.update_layout(showlegend=False)

    return apply_theme(
        figure,
        "Order-Level Shipping Duration Distribution",
        height=650,
    )


def create_product_pareto(
    dataframe: pd.DataFrame,
) -> go.Figure:
    """Analyze cumulative revenue concentration across products."""
    products = (
        dataframe.groupby("Product ID", as_index=False)
        .agg(Revenue=("Sales", "sum"))
        .sort_values("Revenue", ascending=False)
        .reset_index(drop=True)
    )

    products["Rank"] = products.index + 1

    products["Cumulative Percentage"] = (
        products["Revenue"].cumsum() / products["Revenue"].sum() * 100
    )

    threshold = int(
        products.loc[
            products["Cumulative Percentage"] >= 80,
            "Rank",
        ].iloc[0]
    )

    figure = go.Figure()

    figure.add_trace(
        go.Scatter(
            x=products["Rank"],
            y=products["Cumulative Percentage"],
            mode="lines",
            name="Cumulative revenue",
            line={
                "color": PRIMARY_COLOR,
                "width": 3,
            },
            fill="tozeroy",
            fillcolor="rgba(37,99,235,0.10)",
            hovertemplate=(
                "Product rank: %{x}<br>Cumulative revenue: %{y:.2f}%<extra></extra>"
            ),
        )
    )

    figure.add_hline(
        y=80,
        line_dash="dash",
        line_color=NEGATIVE_COLOR,
        annotation_text="80% revenue threshold",
    )

    figure.add_vline(
        x=threshold,
        line_dash="dot",
        line_color="#D97706",
    )

    figure.add_annotation(
        x=threshold,
        y=80,
        text=f"{threshold:,} products",
        showarrow=True,
        arrowhead=2,
        ax=65,
        ay=-55,
    )

    figure.update_xaxes(title_text="Products Ranked by Revenue")

    figure.update_yaxes(
        title_text="Cumulative Revenue (%)",
        range=[0, 105],
    )

    return apply_theme(
        figure,
        "Product Revenue Concentration — Pareto Analysis",
        height=650,
    )


def generate_all_visualizations(
    dataframe: pd.DataFrame,
    output_directory: Path = FIGURES_DIR,
) -> list[Path]:
    """Generate and export all interactive EDA visualizations."""
    working = prepare_visualization_data(dataframe)

    output_directory = Path(output_directory)
    output_directory.mkdir(parents=True, exist_ok=True)

    chart_builders = (
        ("01_executive_kpi_dashboard", create_kpi_dashboard),
        ("02_monthly_revenue_profit", create_monthly_trends),
        ("03_product_hierarchy_treemap", create_product_treemap),
        ("04_regional_profitability_heatmap", create_regional_heatmap),
        ("05_discount_profitability", create_discount_analysis),
        ("06_profit_contribution_waterfall", create_profit_waterfall),
        ("07_shipping_duration_distribution", create_shipping_distribution),
        ("08_product_revenue_pareto", create_product_pareto),
    )

    generated_files = []

    for filename, builder in chart_builders:
        logger.info("Generating visualization: %s", filename)

        figure = builder(working)
        output_path = output_directory / f"{filename}.html"

        figure.write_html(
            str(output_path),
            include_plotlyjs=True,
            full_html=True,
            auto_open=False,
            config={
                "displaylogo": False,
                "responsive": True,
                "scrollZoom": True,
                "toImageButtonOptions": {
                    "format": "png",
                    "filename": filename,
                    "scale": 2,
                },
            },
        )

        generated_files.append(output_path)

        logger.info("Visualization saved: %s", output_path.name)

    return generated_files
