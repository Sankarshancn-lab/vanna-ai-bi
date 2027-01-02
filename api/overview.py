"""Read-only, parameterized executive analytics."""

from datetime import date, timedelta
from typing import Annotated, Any

from fastapi import APIRouter, HTTPException, Query, Request
from pydantic import BaseModel, Field

from api.auth.routes import Store
from api.dataset_scope import DATASET_PATTERN, imported_connection
from src.database_manager import readonly_connection

router = APIRouter(prefix="/api/v1/analytics", tags=["Analytics"])


class KPIs(BaseModel):
    revenue: float
    profit: float
    margin: float | None
    orders: int
    customers: int
    average_order_value: float | None
    loss_lines: int
    negative_profit: float


class Point(BaseModel):
    label: str
    revenue: float
    profit: float
    orders: int
    customers: int


class FilterOptions(BaseModel):
    regions: list[str]
    categories: list[str]
    segments: list[str]
    first_date: str | None
    last_date: str | None


class Comparison(BaseModel):
    current_start: str | None = None
    current_end: str | None = None
    previous_start: str | None = None
    previous_end: str | None = None
    available: bool = False
    reason: str | None = None
    changes: dict[str, float | None] = Field(default_factory=dict)


class OverviewResponse(BaseModel):
    dataset_id: str = "superstore"
    kpis: KPIs
    monthly: list[Point]
    regions: list[Point]
    categories: list[Point]
    options: FilterOptions
    comparison: Comparison


def read_kpis(connection: Any, where: str, values: list[str]) -> KPIs:
    """Aggregate trusted SQL fragments with bound values."""
    row = connection.execute(
        """
        SELECT COALESCE(SUM(sales), 0), COALESCE(SUM(profit), 0),
               COUNT(DISTINCT order_id), COUNT(DISTINCT customer_id),
               COALESCE(SUM(CASE WHEN profit < 0 THEN 1 ELSE 0 END), 0),
               COALESCE(SUM(CASE WHEN profit < 0 THEN profit ELSE 0 END), 0)
        FROM order_items
        """ + where,
        values,
    ).fetchone()
    revenue, profit, orders, customers, loss_lines, negative_profit = row
    return KPIs(
        revenue=revenue,
        profit=profit,
        margin=100 * profit / revenue if revenue else None,
        orders=orders,
        customers=customers,
        average_order_value=revenue / orders if orders else None,
        loss_lines=loss_lines,
        negative_profit=negative_profit,
    )


def compare_periods(
    connection: Any,
    kpis: KPIs,
    first: str | None,
    last: str | None,
    start_date: date | None,
    end_date: date | None,
    region: str | None,
    category: str | None,
    segment: str | None,
) -> Comparison:
    """Compare immediately preceding equal-length inclusive date windows."""
    if not first or not last:
        return Comparison(reason="No recorded date range.")
    earliest, latest = date.fromisoformat(first), date.fromisoformat(last)
    start, end = start_date or earliest, end_date or latest
    result = Comparison(current_start=start.isoformat(), current_end=end.isoformat())
    if not earliest <= start <= end <= latest:
        result.reason = "Selected dates extend outside the recorded data range."
        return result
    days = (end - start).days + 1
    if start.toordinal() - days < earliest.toordinal():
        result.reason = "Not enough earlier data. Select a shorter date range."
        return result
    prior_start = start - timedelta(days=days)
    prior_end = start - timedelta(days=1)
    result.previous_start = prior_start.isoformat()
    result.previous_end = prior_end.isoformat()
    conditions = ["order_date >= ?", "order_date <= ?"]
    values = [prior_start.isoformat(), prior_end.isoformat()]
    for expression, value in (
        ("region = ?", region),
        ("category = ?", category),
        ("segment = ?", segment),
    ):
        if value is not None:
            conditions.append(expression)
            values.append(value)
    previous = read_kpis(connection, " WHERE " + " AND ".join(conditions), values)
    if not previous.orders:
        result.reason = "No matching orders in the comparison period."
        return result
    if not kpis.orders:
        result.reason = "No matching orders in the selected period."
        return result

    def percentage(current: float | None, baseline: float | None) -> float | None:
        if current is None or baseline is None or baseline <= 0:
            return None
        return 100 * (current - baseline) / baseline

    result.changes = {
        "revenue": percentage(kpis.revenue, previous.revenue),
        "profit": percentage(kpis.profit, previous.profit),
        "orders": percentage(kpis.orders, previous.orders),
        "customers": percentage(kpis.customers, previous.customers),
        "average_order_value": percentage(
            kpis.average_order_value, previous.average_order_value
        ),
        "margin": (
            kpis.margin - previous.margin
            if kpis.margin is not None and previous.margin is not None
            else None
        ),
    }
    result.available = True
    return result


def calculate_overview(
    connection: Any,
    start_date: date | None = None,
    end_date: date | None = None,
    region: str | None = None,
    category: str | None = None,
    segment: str | None = None,
) -> OverviewResponse:
    """Calculate all metrics from one read-only database snapshot."""
    if start_date and end_date and start_date > end_date:
        raise ValueError("Start date must be on or before end date.")

    conditions: list[str] = []
    values: list[str] = []

    for expression, value in (
        ("order_date >= ?", start_date.isoformat() if start_date else None),
        ("order_date <= ?", end_date.isoformat() if end_date else None),
        ("region = ?", region),
        ("category = ?", category),
        ("segment = ?", segment),
    ):
        if value is not None:
            conditions.append(expression)
            values.append(value)

    where = " WHERE " + " AND ".join(conditions) if conditions else ""
    kpis = read_kpis(connection, where, values)

    def series(dimension: str, ordering: str) -> list[Point]:
        # Both SQL fragments are selected internally, never from request data.
        sql = (
            f"SELECT {dimension} AS label, SUM(sales), SUM(profit), "
            f"COUNT(DISTINCT order_id), COUNT(DISTINCT customer_id) "
            f"FROM order_items{where} "
            f"GROUP BY label ORDER BY {ordering}"
        )
        return [
            Point(label=r[0], revenue=r[1], profit=r[2], orders=r[3], customers=r[4])
            for r in connection.execute(sql, values)
        ]

    def options(column: str) -> list[str]:
        return [
            r[0] for r in connection.execute(
                f"SELECT DISTINCT {column} FROM order_items ORDER BY {column}"
            )
        ]

    first, last = connection.execute(
        "SELECT MIN(order_date), MAX(order_date) FROM order_items"
    ).fetchone()

    monthly = series("substr(order_date, 1, 7)", "label")
    if monthly and first and last:
        start = max(start_date or date.fromisoformat(first), date.fromisoformat(first))
        end = min(end_date or date.fromisoformat(last), date.fromisoformat(last))
        month = start.replace(day=1)
        by_month = {point.label: point for point in monthly}
        monthly = []
        while month <= end:
            label = month.isoformat()[:7]
            monthly.append(by_month.get(label) or Point(
                label=label, revenue=0, profit=0, orders=0, customers=0
            ))
            if month.year == 9999 and month.month == 12:
                break
            month = date(
                month.year + (month.month == 12), month.month % 12 + 1, 1
            )

    return OverviewResponse(
        kpis=kpis,
        comparison=compare_periods(
            connection, kpis, first, last, start_date, end_date,
            region, category, segment,
        ),
        monthly=monthly,
        regions=series("region", "SUM(sales) DESC, label"),
        categories=series("category", "SUM(sales) DESC, label"),
        options=FilterOptions(
            regions=options("region"),
            categories=options("category"),
            segments=options("segment"),
            first_date=first,
            last_date=last,
        ),
    )


@router.get("/overview", response_model=OverviewResponse)
def overview(
    request: Request,
    store: Store,
    dataset_id: Annotated[str, Query(pattern=DATASET_PATTERN)] = "superstore",
    start_date: date | None = None,
    end_date: date | None = None,
    region: Annotated[str | None, Query(max_length=100)] = None,
    category: Annotated[str | None, Query(max_length=100)] = None,
    segment: Annotated[str | None, Query(max_length=100)] = None,
) -> OverviewResponse:
    """Return filtered executive KPIs and chart-ready series."""
    if start_date and end_date and start_date > end_date:
        raise HTTPException(
            status_code=422,
            detail="Start date must be on or before end date.",
        )
    if len(request.query_params.getlist("dataset_id")) > 1:
        raise HTTPException(422, "Duplicate dataset selection.")
    try:
        context = (readonly_connection() if dataset_id == "superstore"
                   else imported_connection(store.path, dataset_id))
        with context as connection:
            connection.execute("BEGIN")
            result = calculate_overview(
                connection, start_date, end_date, region, category, segment
            )
            return result.model_copy(update={"dataset_id": dataset_id})
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(
            status_code=503,
            detail="Business analytics are currently unavailable.",
        ) from exc
