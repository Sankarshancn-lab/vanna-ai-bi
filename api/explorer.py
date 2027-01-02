"""Curated business analytics: allowlisted grouping, bound filters, real SQL."""

from datetime import date
from typing import Annotated, Any, Literal

from fastapi import APIRouter, HTTPException, Query, Request
from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from api.auth.routes import Store
from api.dataset_scope import DATASET_PATTERN, imported_connection
from api.overview import FilterOptions, KPIs, read_kpis
from src.database_manager import readonly_connection

router = APIRouter(prefix="/api/v1/analytics", tags=["Analytics"])

Dimension = Literal[
    "month",
    "region",
    "state",
    "category",
    "sub_category",
    "segment",
    "customer",
    "product",
    "ship_mode",
]
Metric = Literal[
    "revenue",
    "profit",
    "margin",
    "orders",
    "customers",
    "quantity",
    "loss_lines",
    "ship_days",
    "discount",
]
Module = Literal[
    "sales", "profitability", "customers", "products", "regions", "shipping"
]


class Scope(BaseModel):
    model_config = ConfigDict(extra="forbid")
    dataset_id: str = Field(default="superstore", pattern=DATASET_PATTERN)
    start_date: date | None = None
    end_date: date | None = None
    region: str = Field(default="", max_length=100)
    category: str = Field(default="", max_length=100)
    segment: str = Field(default="", max_length=100)

    @field_validator("region", "category", "segment")
    @classmethod
    def safe_text(cls, value: str) -> str:
        if value and not value.isprintable():
            raise ValueError("Invalid business filter.")
        return value

    @model_validator(mode="after")
    def valid_dates(self):
        if self.start_date and self.end_date and self.start_date > self.end_date:
            raise ValueError("Start date must be on or before end date.")
        return self


class ExplorerQuery(Scope):
    module: Module = "sales"
    dimension: Dimension = "month"
    metric: Metric = "revenue"
    direction: Literal["asc", "desc"] = "desc"
    limit: int = Field(default=20, ge=5, le=100)
    loss_only: bool = False


class Operations(BaseModel):
    lines: int
    quantity: int
    ship_days: float | None
    discount: float | None


class Group(Operations):
    key: str
    label: str
    revenue: float
    profit: float
    margin: float | None
    orders: int
    customers: int
    loss_lines: int
    negative_profit: float
    revenue_share: float | None


class ExplorerResponse(BaseModel):
    query: ExplorerQuery
    options: FilterOptions
    totals: KPIs
    operations: Operations
    group_count: int
    matched_groups: int
    loss_groups: int
    rows: list[Group]


# SQL fragments are chosen ONLY from trusted constants; no user SQL or identifiers.
_GROUPS = {
    "month": ("substr(order_date, 1, 7)", "substr(order_date, 1, 7)"),
    "region": ("region", "region"),
    "state": ("state", "state"),
    "category": ("category", "category"),
    "sub_category": ("sub_category", "sub_category"),
    "segment": ("segment", "segment"),
    "customer": ("customer_id", "customer_id"),
    "product": ("product_id", "MIN(product_name)"),
    "ship_mode": ("ship_mode", "ship_mode"),
}
_METRICS = {
    "revenue": "revenue",
    "profit": "profit",
    "margin": "margin",
    "orders": "orders",
    "customers": "customers",
    "quantity": "quantity",
    "loss_lines": "loss_lines",
    "ship_days": "ship_days",
    "discount": "discount",
}
_OPERATIONS = """
    COUNT(*) AS lines, COALESCE(SUM(quantity), 0) AS quantity,
    AVG(julianday(ship_date) - julianday(order_date)) AS ship_days,
    AVG(discount) * 100 AS discount
"""


def scope_where(scope: Scope) -> tuple[str, list[str]]:
    conditions, values = [], []
    for expr, value in (
        ("order_date >= ?", scope.start_date.isoformat() if scope.start_date else ""),
        ("order_date <= ?", scope.end_date.isoformat() if scope.end_date else ""),
        ("region = ?", scope.region),
        ("category = ?", scope.category),
        ("segment = ?", scope.segment),
    ):
        if value:
            conditions.append(expr)
            values.append(value)
    return (" WHERE " + " AND ".join(conditions) if conditions else ""), values


def calculate_explorer(connection: Any, query: ExplorerQuery) -> ExplorerResponse:
    where, values = scope_where(query)
    totals = read_kpis(connection, where, values)
    operations = Operations(
        **dict(
            zip(
                ("lines", "quantity", "ship_days", "discount"),
                connection.execute(
                    f"SELECT {_OPERATIONS} FROM order_items{where}", values
                ).fetchone(),
                strict=True,
            )
        )
    )
    key, label = _GROUPS[query.dimension]
    metric = _METRICS[query.metric]
    direction = "ASC" if query.direction == "asc" else "DESC"
    cte = f"""
        WITH grouped AS (
            SELECT {key} AS group_key, {label} AS label,
                   SUM(sales) AS revenue, SUM(profit) AS profit,
                   100.0 * SUM(profit) / NULLIF(SUM(sales), 0) AS margin,
                   COUNT(DISTINCT order_id) AS orders,
                   COUNT(DISTINCT customer_id) AS customers,
                   SUM(CASE WHEN profit < 0 THEN 1 ELSE 0 END) AS loss_lines,
                   SUM(CASE WHEN profit < 0 THEN profit ELSE 0 END) AS negative_profit,
                   {_OPERATIONS}
            FROM order_items{where}
            GROUP BY {key}
        )
    """
    all_groups, loss_groups = connection.execute(
        cte + "SELECT COUNT(*), COALESCE(SUM(profit < 0), 0) FROM grouped", values
    ).fetchone()
    matching = " WHERE profit < 0" if query.loss_only else ""
    columns = (
        "key",
        "label",
        "revenue",
        "profit",
        "margin",
        "orders",
        "customers",
        "loss_lines",
        "negative_profit",
        "lines",
        "quantity",
        "ship_days",
        "discount",
    )
    rows = []
    for row in connection.execute(
        cte
        + """
        SELECT group_key, label, revenue, profit, margin, orders, customers,
               loss_lines, negative_profit, lines, quantity, ship_days, discount
        FROM grouped
        """
        + matching
        + f"""
        ORDER BY ({metric} IS NULL), {metric} {direction}, group_key ASC LIMIT ?
        """,
        [*values, query.limit],
    ):
        result = dict(zip(columns, row, strict=True))
        # Negative or zero aggregate sales do not yield an interpretable sales share.
        result["revenue_share"] = (
            100 * result["revenue"] / totals.revenue
            if totals.revenue > 0 and result["revenue"] >= 0
            else None
        )
        rows.append(Group(**result))

    def options(column: Literal["region", "category", "segment"]) -> list[str]:
        return [
            r[0]
            for r in connection.execute(
                f"SELECT DISTINCT {column} FROM order_items ORDER BY {column}"
            )
        ]

    first, last = connection.execute(
        "SELECT MIN(order_date), MAX(order_date) FROM order_items"
    ).fetchone()
    return ExplorerResponse(
        query=query,
        totals=totals,
        operations=operations,
        group_count=all_groups,
        matched_groups=loss_groups if query.loss_only else all_groups,
        loss_groups=loss_groups,
        rows=rows,
        options=FilterOptions(
            regions=options("region"),
            categories=options("category"),
            segments=options("segment"),
            first_date=first,
            last_date=last,
        ),
    )


@router.get("/explorer", response_model=ExplorerResponse)
def explorer(
    request: Request, store: Store, query: Annotated[ExplorerQuery, Query()]
) -> ExplorerResponse:
    if len(request.query_params.getlist("dataset_id")) > 1:
        raise HTTPException(422, "Duplicate dataset selection.")
    try:
        context = (readonly_connection() if query.dataset_id == "superstore"
                   else imported_connection(store.path, query.dataset_id))
        with context as connection:
            connection.execute("BEGIN")
            return calculate_explorer(connection, query)
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(
            status_code=503, detail="Business explorer is currently unavailable."
        ) from exc
