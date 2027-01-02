"""Bounded, dataset-independent monthly forecasting and retrospective anomalies.

SQL aggregation happens in the caller's explicitly selected read-only database.
The algorithms never receive raw customer/order records or call the LLM.
"""
from __future__ import annotations

import calendar
import math
import warnings
from dataclasses import dataclass
from datetime import date
from typing import Any, Literal

import numpy as np

Metric = Literal["revenue", "units", "profit"]
MAX_MONTHS = 240
MIN_MONTHS = 24
HOLDOUT_MONTHS = 6
SEASON = 12
MODEL_NAMES = ("seasonal_naive", "ets", "arima")


@dataclass(frozen=True)
class Month:
    month: str
    value: float | None
    eligible: bool


@dataclass(frozen=True)
class MonthlyHistory:
    first_date: str | None
    last_date: str | None
    months: tuple[Month, ...]


class HistoryError(ValueError):
    """Invalid or unsupported history; never substitute another dataset."""


def month_index(value: date) -> int:
    return value.year * 12 + value.month - 1


def month_label(index: int) -> str:
    year, month = divmod(index, 12)
    if not 1 <= year <= 9999:
        raise HistoryError("Forecast dates exceed the supported calendar range.")
    return f"{year:04d}-{month + 1:02d}"


def read_monthly(connection: Any, metric: Metric) -> MonthlyHistory:
    """Return observed totals, retaining gaps as unknown rather than zero."""
    if metric not in {"revenue", "units", "profit"}:
        raise HistoryError("Unsupported forecast metric.")
    first_raw, last_raw = connection.execute(
        "SELECT MIN(order_date), MAX(order_date) FROM order_items"
    ).fetchone()
    if first_raw is None and last_raw is None:
        return MonthlyHistory(None, None, ())
    first = date.fromisoformat(first_raw)
    last = date.fromisoformat(last_raw)
    start, end = month_index(first), month_index(last)
    if end < start or end - start + 1 > MAX_MONTHS:
        raise HistoryError("Predictive analytics supports up to 240 calendar months.")
    # Interpolation below uses one of three hardcoded SQL expressions only.
    expression = {"revenue": "SUM(sales)", "units": "SUM(quantity)", "profit": "SUM(profit)"}[metric]
    rows = connection.execute(f"""
        SELECT SUBSTR(order_date, 1, 7) AS month, {expression}
        FROM order_items GROUP BY month ORDER BY month
    """).fetchall()
    values = {month: float(value) for month, value in rows}
    if any(not math.isfinite(value) or (metric != "profit" and value < 0) for value in values.values()):
        raise HistoryError("Dataset contains unsupported monthly totals.")
    months = []
    for index in range(start, end + 1):
        label = month_label(index)
        value = values.get(label)
        full = not (index == start and first.day != 1) and not (
            index == end and last.day != calendar.monthrange(last.year, last.month)[1]
        )
        months.append(Month(label, value, full and value is not None))
    return MonthlyHistory(first.isoformat(), last.isoformat(), tuple(months))


def eligible_history(history: MonthlyHistory) -> tuple[Month, ...]:
    """Use only contiguous complete observed months; no silent gap imputation."""
    months = list(history.months)
    # Only boundary months may be partial; internal gaps invalidate the run.
    if months and not months[0].eligible:
        months.pop(0)
    if months and not months[-1].eligible:
        months.pop()
    if any(not item.eligible or item.value is None for item in months):
        return ()
    return tuple(months)


def fit_predict(name: str, values: np.ndarray, steps: int) -> np.ndarray:
    """Fit one fixed model, using training values only, and forecast forward."""
    if name == "seasonal_naive":
        prediction = np.resize(values[-SEASON:], steps)
    elif name == "ets":
        from statsmodels.tsa.holtwinters import ExponentialSmoothing

        seasonal = "add" if len(values) >= 2 * SEASON else None
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            model = ExponentialSmoothing(
                values, trend="add", damped_trend=True, seasonal=seasonal,
                seasonal_periods=SEASON if seasonal else None,
                initialization_method="estimated",
            ).fit(optimized=True)
        details = getattr(model, "mle_retvals", None)
        if details is not None and not details.get("success", True):
            raise ValueError("ETS optimization did not converge.")
        prediction = model.forecast(steps)
    elif name == "arima":
        from statsmodels.tsa.arima.model import ARIMA

        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            model = ARIMA(values, order=(0, 1, 1)).fit()
        if not model.mle_retvals.get("converged", True):
            raise ValueError("ARIMA optimization did not converge.")
        prediction = model.forecast(steps)
    else:
        raise ValueError("Unknown model.")
    result = np.asarray(prediction, dtype=float)
    if result.shape != (steps,) or not np.isfinite(result).all():
        raise ValueError("Model did not produce finite forecasts.")
    return result


def error_metrics(actual: np.ndarray, predicted: np.ndarray) -> dict[str, float | None]:
    errors = actual - predicted
    return {
        "mae": float(np.mean(np.abs(errors))),
        "rmse": float(np.sqrt(np.mean(errors**2))),
        "mape": float(100 * np.mean(np.abs(errors / actual))) if np.all(actual != 0) else None,
    }


def evaluate_models(values: np.ndarray, steps: int, *, nonnegative: bool = True) -> tuple[str, list[dict], np.ndarray, np.ndarray]:
    """Compare on one chronological holdout, then refit the winner on all history."""
    train, test = values[:-HOLDOUT_MONTHS], values[-HOLDOUT_MONTHS:]
    scores: list[dict] = []
    predictions: dict[str, np.ndarray] = {}
    for name in MODEL_NAMES:
        try:
            predicted = fit_predict(name, train, len(test))
            if nonnegative:
                predicted = np.maximum(predicted, 0.0)
            scores.append({"model": name, "status": "ok", **error_metrics(test, predicted)})
            predictions[name] = predicted
        except (ValueError, RuntimeError, FloatingPointError, np.linalg.LinAlgError):
            scores.append({"model": name, "status": "fit_failed", "mae": None, "rmse": None, "mape": None})
    ranked = sorted((row for row in scores if row["status"] == "ok"),
                    key=lambda row: (row["mae"], row["rmse"], MODEL_NAMES.index(row["model"])))
    for row in ranked:
        name = row["model"]
        try:
            future = fit_predict(name, values, steps)
            if nonnegative:
                future = np.maximum(future, 0.0)
        except (ValueError, RuntimeError, FloatingPointError, np.linalg.LinAlgError):
            row["status"] = "refit_failed"
            continue
        return name, scores, future, predictions[name]
    raise HistoryError("No forecast model could complete the backtest and final fit.")


def detect_anomalies(months: tuple[Month, ...], values: np.ndarray) -> list[dict]:
    """Screen monthly year-over-year differences with robust MAD and Isolation Forest."""
    from sklearn.ensemble import IsolationForest

    changes = values[SEASON:] - values[:-SEASON]
    median = float(np.median(changes))
    mad = float(np.median(np.abs(changes - median)))
    scale = 1.4826 * mad
    tolerance = max(1e-9, abs(median) * 1e-9)
    isolation = np.zeros(len(changes))
    isolated = np.zeros(len(changes), dtype=bool)
    if np.ptp(changes) > tolerance:
        model = IsolationForest(n_estimators=100, contamination="auto", random_state=42, n_jobs=1)
        features = changes.reshape(-1, 1)
        model.fit(features)
        isolation = model.decision_function(features)
        isolated = isolation < 0
    findings = []
    for i, residual in enumerate(changes):
        distance = abs(float(residual) - median)
        robust_score = distance / scale if scale > tolerance else None
        robust = robust_score > 3.5 if robust_score is not None else distance > tolerance
        methods = (["robust_mad"] if robust else []) + (["isolation_forest"] if isolated[i] else [])
        findings.append({
            "month": months[i + SEASON].month,
            "actual": float(values[i + SEASON]),
            "prior_year": float(values[i]),
            "year_over_year_change": float(residual),
            "robust_score": robust_score,
            "isolation_score": float(isolation[i]),
            "flagged": bool(methods),
            "methods": methods,
        })
    return findings


def predictive_result(history: MonthlyHistory, metric: Metric, horizon: int) -> dict:
    if not 1 <= horizon <= 12:
        raise HistoryError("Forecast horizon must be 1–12 months.")
    eligible = eligible_history(history)
    result = {
        "metric": metric, "horizon": horizon, "first_date": history.first_date,
        "last_date": history.last_date, "eligible_months": len(eligible),
        "minimum_months": MIN_MONTHS,
        "history": [{"month": row.month, "value": row.value, "eligible": row.eligible} for row in history.months],
        "status": "insufficient_history", "message": "At least 24 contiguous complete observed months are required. Missing months are not filled with zero.",
        "selected_model": None, "models": [], "backtest": [], "forecast": [], "anomalies": [],
    }
    if len(eligible) < MIN_MONTHS:
        return result
    values = np.array([row.value for row in eligible], dtype=float)
    final_observed = date.fromisoformat(history.months[-1].month + "-01")
    final_eligible = date.fromisoformat(eligible[-1].month + "-01")
    # If the last observed month is partial, forecast through it but do not
    # present a future prediction for a month containing recorded transactions.
    gap = month_index(final_observed) - month_index(final_eligible)
    model, scores, future, holdout = evaluate_models(values, horizon + gap, nonnegative=metric != "profit")
    error = float(np.max(np.abs(values[-HOLDOUT_MONTHS:] - holdout)))
    forecast = []
    for index, estimate in enumerate(future[gap:], 1):
        # An explicitly heuristic band, not a calibrated confidence interval.
        width = error * math.sqrt(index + gap)
        forecast.append({"month": month_label(month_index(final_observed) + index),
                         "estimate": float(estimate), "lower": float(estimate) - width if metric == "profit" else max(0.0, float(estimate) - width),
                         "upper": float(estimate) + width})
    result.update({
        "status": "ready", "message": "Forecasts are estimates. Error bands are illustrative, not calibrated prediction intervals.",
        "selected_model": model, "models": scores,
        "backtest": [{"month": row.month, "actual": float(row.value), "predicted": float(predicted)}
                     for row, predicted in zip(eligible[-HOLDOUT_MONTHS:], holdout, strict=True)],
        "forecast": forecast, "anomalies": detect_anomalies(eligible, values),
    })
    return result
