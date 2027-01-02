"""Authenticated, explicitly dataset-scoped predictive analytics API."""
import logging
from threading import Lock
from typing import Annotated, Literal

from fastapi import APIRouter, HTTPException, Query, Request
from pydantic import BaseModel

from api.auth.routes import Store
from api.dataset_scope import DATASET_PATTERN, imported_connection
from src.database_manager import readonly_connection
from src.predictive_analytics import HistoryError, Metric, predictive_result, read_monthly

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/v1/analytics", tags=["Predictive analytics"])
PREDICTIVE_LOCK = Lock()


class HistoryPoint(BaseModel):
    month: str
    value: float | None
    eligible: bool


class ModelScore(BaseModel):
    model: Literal["seasonal_naive", "ets", "arima"]
    status: Literal["ok", "fit_failed", "refit_failed"]
    mae: float | None
    rmse: float | None
    mape: float | None


class ForecastPoint(BaseModel):
    month: str
    estimate: float
    lower: float
    upper: float


class BacktestPoint(BaseModel):
    month: str
    actual: float
    predicted: float


class AnomalyPoint(BaseModel):
    month: str
    actual: float
    prior_year: float
    year_over_year_change: float
    robust_score: float | None
    isolation_score: float
    flagged: bool
    methods: list[Literal["robust_mad", "isolation_forest"]]


class PredictiveResponse(BaseModel):
    dataset_id: str
    metric: Metric
    horizon: int
    first_date: str | None
    last_date: str | None
    eligible_months: int
    minimum_months: int
    status: Literal["ready", "insufficient_history"]
    message: str
    selected_model: str | None
    history: list[HistoryPoint]
    models: list[ModelScore]
    backtest: list[BacktestPoint]
    forecast: list[ForecastPoint]
    anomalies: list[AnomalyPoint]


@router.get("/predictive", response_model=PredictiveResponse)
def predictive(
    request: Request,
    store: Store,
    dataset_id: Annotated[str, Query(pattern=DATASET_PATTERN)] = "superstore",
    metric: Metric = "revenue",
    horizon: Annotated[int, Query(ge=1, le=12)] = 6,
) -> PredictiveResponse:
    if any(len(request.query_params.getlist(name)) > 1 for name in ("dataset_id", "metric", "horizon")):
        raise HTTPException(422, "Duplicate predictive query parameter.")
    if not PREDICTIVE_LOCK.acquire(blocking=False):
        raise HTTPException(429, "Predictive analytics is busy. Retry shortly.")
    try:
        context = (readonly_connection() if dataset_id == "superstore"
                   else imported_connection(store.path, dataset_id))
        with context as connection:
            connection.execute("BEGIN")
            history = read_monthly(connection, metric)
        return PredictiveResponse(dataset_id=dataset_id, **predictive_result(history, metric, horizon))
    except HTTPException:
        raise
    except HistoryError as exc:
        raise HTTPException(422, str(exc)) from exc
    except Exception as exc:
        logger.warning("Predictive analytics failed: %s", type(exc).__name__)
        raise HTTPException(503, "Predictive analytics is currently unavailable.") from exc
    finally:
        PREDICTIVE_LOCK.release()
