"""Independent deterministic data, chronology, model and anomaly checks."""
import calendar
import sqlite3
from contextlib import closing

import numpy as np
import pytest

from src import predictive_analytics as analytics


def history(months=48, *, missing=None, partial=False, multiplier=1.0):
    with closing(sqlite3.connect(":memory:")) as conn:
        conn.execute("CREATE TABLE order_items (order_date TEXT, sales REAL, quantity INTEGER)")
        for index in range(months):
            if index == missing:
                continue
            year, zero_month = divmod(2020 * 12 + index, 12)
            month = zero_month + 1
            last = calendar.monthrange(year, month)[1]
            # Two rows per month with an independently calculated total.
            first_day = 2 if partial and index == 0 else 1
            end_day = last - 1 if partial and index == months - 1 else last
            value = (100 + 5 * index + 12 * np.sin(index * np.pi / 6)) * multiplier
            conn.executemany("INSERT INTO order_items VALUES (?, ?, ?)", [
                (f"{year}-{month:02d}-{first_day:02d}", float(value), index + 1),
                (f"{year}-{month:02d}-{end_day:02d}", float(value), index + 2),
            ])
        return analytics.read_monthly(conn, "revenue"), analytics.read_monthly(conn, "units")


def test_monthly_aggregation_and_data_sufficiency():
    revenue, units = history(1)
    assert revenue.months[0].value == pytest.approx(200)
    assert units.months[0].value == 3
    result = analytics.predictive_result(revenue, "revenue", 6)
    assert result["status"] == "insufficient_history"
    assert result["forecast"] == result["anomalies"] == result["models"] == []
    gap, _ = history(missing=10)
    assert gap.months[10].value is None
    assert analytics.predictive_result(gap, "revenue", 6)["status"] == "insufficient_history"


def test_partial_edges_and_month_labels():
    revenue, _ = history(partial=True)
    assert not revenue.months[0].eligible and not revenue.months[-1].eligible
    complete = analytics.eligible_history(revenue)
    assert len(complete) == 46
    assert complete[0].month == "2020-02" and complete[-1].month == "2023-11"


def test_independent_holdout_and_final_fit(monkeypatch):
    values = np.arange(1, 49, dtype=float)
    seen = []

    def predict(name, observed, steps):
        seen.append((name, observed.copy(), steps))
        return np.repeat(observed[-1], steps)

    monkeypatch.setattr(analytics, "fit_predict", predict)
    model, scores, forecast, holdout = analytics.evaluate_models(values, 6)
    assert model == "seasonal_naive"
    assert len(scores) == 3
    assert all(np.array_equal(call[1], values[:-6]) for call in seen[:3])
    assert np.array_equal(seen[3][1], values)
    assert np.all(holdout == 42) and np.all(forecast == 48)
    assert scores[0]["mae"] == pytest.approx(3.5)
    assert analytics.error_metrics(np.array([0., 1.]), np.array([1., 1.]))["mape"] is None


def test_real_models_and_anomaly_detection():
    revenue, _ = history(partial=True)
    result = analytics.predictive_result(revenue, "revenue", 6)
    assert result["status"] == "ready"
    assert result["selected_model"] in analytics.MODEL_NAMES
    assert {row["model"] for row in result["models"]} == set(analytics.MODEL_NAMES)
    assert result["models"][0]["status"] == "ok"
    assert len(result["backtest"]) == 6 and len(result["forecast"]) == 6
    assert result["forecast"][0]["month"] == "2024-01"
    assert all(0 <= row["lower"] <= row["estimate"] <= row["upper"] for row in result["forecast"])
    assert len(result["anomalies"]) == 46 - 12
    assert analytics.predictive_result(revenue, "revenue", 6)["forecast"] == result["forecast"]


def test_robust_anomaly_detects_injected_spike():
    monthly, _ = history()
    months = analytics.eligible_history(monthly)
    values = np.ones(len(months)) * 100
    values[-1] = 1000
    anomalies = analytics.detect_anomalies(months, values)
    assert anomalies[-1]["flagged"] and "robust_mad" in anomalies[-1]["methods"]
    assert anomalies[-1]["month"] == months[-1].month


def test_signed_profit_is_not_clamped(monkeypatch):
    monthly, _ = history()
    signed = np.linspace(-300, -100, len(monthly.months))
    months = tuple(analytics.Month(row.month, float(value), True) for row, value in zip(monthly.months, signed, strict=True))
    actual = analytics.MonthlyHistory(monthly.first_date, monthly.last_date, months)
    monkeypatch.setattr(analytics, "fit_predict", lambda _name, values, steps: np.repeat(values[-1], steps))
    prediction = analytics.predictive_result(actual, "profit", 3)
    assert prediction["forecast"][0]["estimate"] == -100
    assert prediction["forecast"][0]["lower"] <= -100 <= prediction["forecast"][0]["upper"]
    assert prediction["backtest"][-1]["predicted"] < 0
