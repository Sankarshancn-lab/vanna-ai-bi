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
            "font": {
                "size": 23,
                "color": TEXT_COLOR,
            },
        },
        font={
            "family": "Arial, sans-serif",
            "size": 13,
            "color": TEXT_COLOR,
        },
        height=height,
        autosize=True,
        paper_bgcolor="#FFFFFF",
        plot_bgcolor="#FFFFFF",
        margin={"l": 80, "r": 60, "t": 105, "b": 90},
        hoverlabel={
            "bgcolor": "#FFFFFF",
            "font_size": 13,
            "bordercolor": "#CBD5E1",
            "font_color": TEXT_COLOR,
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
        automargin=True,
        tickfont={"size": 12},
    )

    figure.update_yaxes(
        gridcolor=GRID_COLOR,
        zerolinecolor=GRID_COLOR,
        automargin=True,
        tickfont={"size": 12},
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

    profit_color = POSITIVE_COLOR if kpis["total_profit"] >= 0 else NEGATIVE_COLOR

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
            profit_color,
        ),
        (
            "Profit Margin",
            kpis["profit_margin_percentage"],
            ".2f",
            "%",
            profit_color,
        ),
        (
            "Total Orders",
            kpis["total_orders"],
            ",.0f",
            "",
            TEXT_COLOR,
        ),
        (
            "Unique Customers",
            kpis["total_customers"],
            ",.0f",
            "",
            TEXT_COLOR,
        ),
        (
            "Average Order Value",
            kpis["average_order_value"],
            ",.2f",
            "",
            PRIMARY_COLOR,
        ),
    )

    figure = make_subplots(
        rows=2,
        cols=3,
        specs=[
            [{"type": "indicator"}] * 3,
            [{"type": "indicator"}] * 3,
        ],
        horizontal_spacing=0.06,
        vertical_spacing=0.15,
    )

    for index, metric in enumerate(metrics):
        label, value, value_format, suffix, color = metric

        figure.add_trace(
            go.Indicator(
                mode="number",
                value=value,
                title={
                    "text": label,
                    "font": {
                        "size": 15,
                        "color": "#64748B",
                    },
                },
                number={
                    "valueformat": value_format,
                    "suffix": suffix,
                    "font": {
                        "size": 30,
                        "color": color,
                    },
                },
            ),
            row=index // 3 + 1,
            col=index % 3 + 1,
        )

    for trace in figure.data:
        x0, x1 = trace.domain.x
        y0, y1 = trace.domain.y

        figure.add_shape(
            type="rect",
            xref="paper",
            yref="paper",
            x0=x0,
            x1=x1,
            y0=y0,
            y1=y1,
            fillcolor="#F8FAFC",
            line={
                "color": "#E2E8F0",
                "width": 1,
            },
            layer="below",
        )

    dates = pd.to_datetime(
        dataframe["Order Date"],
        format=DATE_FORMAT,
        errors="raise",
    )

    start_date = dates.min().strftime("%d %b %Y")
    end_date = dates.max().strftime("%d %b %Y")

    figure = apply_theme(
        figure,
        "Executive Business Performance",
        height=440,
    )

    figure.add_annotation(
        xref="paper",
        yref="paper",
        x=0,
        y=1.08,
        text=f"Reporting period: {start_date} - {end_date}",
        showarrow=False,
        xanchor="left",
        font={
            "size": 12,
            "color": "#64748B",
        },
    )

    figure.update_layout(
        margin={"l": 35, "r": 35, "t": 110, "b": 35},
        showlegend=False,
    )

    return figure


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
            line={
                "color": PRIMARY_COLOR,
                "width": 2.5,
            },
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
            hovertemplate=("%{x|%b %Y}<br>Rolling average: %{y:,.2f}<extra></extra>"),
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
        tickformat="%b %Y",
        dtick="M6",
        tickangle=-30,
        row=2,
        col=1,
    )

    figure = apply_theme(
        figure,
        "Monthly Revenue and Profitability Trends",
        height=720,
    )

    figure.update_layout(
        hovermode="x unified",
        margin={"l": 85, "r": 55, "t": 115, "b": 110},
    )

    return figure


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
        texttemplate=(
            "<b>%{label}</b><br>%{value:,.2f}<br>%{percentParent:.1%} of parent"
        ),
        marker={
            "line": {
                "width": 2,
                "color": "white",
            },
        },
    )

    figure.update_layout(
        uniformtext={
            "minsize": 10,
            "mode": "hide",
        },
    )

    figure.update_coloraxes(
        colorbar_title="Profit margin (%)",
    )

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
        texttemplate="%{z:.2f}%",
        xgap=2,
        ygap=2,
        hovertemplate=(
            "Region: %{y}<br>Segment: %{x}<br>Profit margin: %{z:.2f}%<extra></extra>"
        ),
    )

    return apply_theme(
        figure,
        "Regional and Customer Segment Profitability",
        height=550,
    )


def create_discount_analysis(
    dataframe: pd.DataFrame,
) -> go.Figure:
    """Analyze associations between discounts and order-line profit."""
    figure = px.scatter(
        dataframe,
        x="Discount Percentage",
        y="Profit",
        color="Category",
        size="Sales",
        size_max=22,
        opacity=0.40,
        color_discrete_sequence=list(COLOR_PALETTE),
        hover_data={
            "Sub-Category": True,
            "Sales": ":,.2f",
            "Profit": ":,.2f",
            "Discount Percentage": ":.1f",
        },
        labels={
            "Discount Percentage": "Discount (%)",
            "Profit": "Order-Line Profit",
            "Sales": "Revenue",
        },
    )

    figure.add_hline(
        y=0,
        line_dash="dash",
        line_color=NEGATIVE_COLOR,
        annotation_text="Break-even",
        annotation_position="top right",
    )

    figure.update_xaxes(
        ticksuffix="%",
        dtick=10,
    )

    figure.update_yaxes(
        tickformat=",.0f",
    )

    figure = apply_theme(
        figure,
        "Discount Levels and Order-Line Profitability",
        height=650,
    )

    figure.add_annotation(
        xref="paper",
        yref="paper",
        x=0,
        y=-0.17,
        text="Marker size represents order-line revenue.",
        showarrow=False,
        xanchor="left",
        font={
            "size": 11,
            "color": "#64748B",
        },
    )

    figure.update_layout(
        margin={"l": 85, "r": 55, "t": 110, "b": 115},
    )

    return figure


def create_profit_waterfall(
    dataframe: pd.DataFrame,
) -> go.Figure:
    """Show positive and negative subcategory profit contributions."""
    grouped = (
        dataframe.groupby("Sub-Category")["Profit"].sum().sort_values(ascending=False)
    )

    labels = grouped.index.tolist() + ["Total Profit"]
    values = grouped.tolist() + [0]

    total_profit = float(grouped.sum())

    custom_data = [
        [float(value), float(running)]
        for value, running in zip(
            grouped,
            grouped.cumsum(),
            strict=True,
        )
    ]

    custom_data.append(
        [total_profit, total_profit],
    )

    hover_templates = [
        (
            "<b>%{x}</b><br>"
            "Individual contribution: %{customdata[0]:,.2f}<br>"
            "Cumulative profit: %{customdata[1]:,.2f}"
            "<extra></extra>"
        )
    ] * len(grouped)

    hover_templates.append(
        "<b>Total Profit</b><br>Net profit: %{customdata[0]:,.2f}<extra></extra>"
    )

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
                },
            },
            increasing={
                "marker": {"color": POSITIVE_COLOR},
            },
            decreasing={
                "marker": {"color": NEGATIVE_COLOR},
            },
            totals={
                "marker": {"color": PRIMARY_COLOR},
            },
            customdata=custom_data,
            hovertemplate=hover_templates,
        )
    )

    figure.update_xaxes(
        tickangle=-40,
    )

    figure.update_yaxes(
        title_text="Cumulative Profit",
        tickformat=",.0f",
    )

    figure = apply_theme(
        figure,
        "Product Subcategory Profit Contribution",
        height=720,
    )

    figure.update_layout(
        margin={"l": 90, "r": 50, "t": 100, "b": 150},
        showlegend=False,
    )

    return figure


def create_shipping_distribution(
    dataframe: pd.DataFrame,
) -> go.Figure:
    """Compare order-level shipping duration by shipping mode."""
    orders = dataframe.drop_duplicates(
        subset=["Order ID"],
    ).copy()

    figure = px.box(
        orders,
        x="Ship Mode",
        y="Shipping Days",
        color="Ship Mode",
        points="outliers",
        color_discrete_sequence=list(COLOR_PALETTE),
        category_orders={
            "Ship Mode": [
                "Same Day",
                "First Class",
                "Second Class",
                "Standard Class",
            ],
        },
        labels={
            "Shipping Days": "Shipping Duration (Days)",
            "Ship Mode": "Shipping Mode",
        },
    )

    figure.update_traces(
        boxmean=True,
        marker={"size": 5},
    )

    figure.update_yaxes(
        dtick=1,
        rangemode="tozero",
    )

    figure = apply_theme(
        figure,
        "Order-Level Shipping Duration Distribution",
        height=570,
    )

    figure.update_layout(
        showlegend=False,
        boxgap=0.45,
    )

    return figure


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

    product_share = threshold / len(products) * 100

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
        text=(f"<b>{threshold:,} products</b><br>{product_share:.1f}% of portfolio"),
        showarrow=True,
        arrowhead=2,
        ax=65,
        ay=-55,
    )

    figure.update_xaxes(
        title_text="Products Ranked by Revenue",
    )

    figure.update_yaxes(
        title_text="Cumulative Revenue (%)",
        range=[0, 105],
    )

    return apply_theme(
        figure,
        "Product Revenue Concentration - Pareto Analysis",
        height=620,
    )


def generate_all_visualizations(
    dataframe: pd.DataFrame,
    output_directory: Path = FIGURES_DIR,
) -> list[Path]:
    """Generate and export all interactive EDA visualizations."""
    working = prepare_visualization_data(dataframe)

    output_directory = Path(output_directory)
    output_directory.mkdir(
        parents=True,
        exist_ok=True,
    )

    chart_builders = (
        (
            "01_executive_kpi_dashboard",
            create_kpi_dashboard,
        ),
        (
            "02_monthly_revenue_profit",
            create_monthly_trends,
        ),
        (
            "03_product_hierarchy_treemap",
            create_product_treemap,
        ),
        (
            "04_regional_profitability_heatmap",
            create_regional_heatmap,
        ),
        (
            "05_discount_profitability",
            create_discount_analysis,
        ),
        (
            "06_profit_contribution_waterfall",
            create_profit_waterfall,
        ),
        (
            "07_shipping_duration_distribution",
            create_shipping_distribution,
        ),
        (
            "08_product_revenue_pareto",
            create_product_pareto,
        ),
    )

    generated_files = []

    for filename, builder in chart_builders:
        logger.info(
            "Generating visualization: %s",
            filename,
        )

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

        logger.info(
            "Visualization saved: %s",
            output_path.name,
        )

    return generated_files
