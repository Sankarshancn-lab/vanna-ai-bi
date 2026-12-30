"""Executive analytics calculation and filter tests."""

import sqlite3
from datetime import date

import pytest
from fastapi.testclient import TestClient

from api.main import app
from api.overview import calculate_overview


@pytest.fixture
def database():
    with sqlite3.connect(":memory:") as connection:
        connection.execute(
            "CREATE TABLE order_items (order_id TEXT, customer_id TEXT, "
            "order_date TEXT, region TEXT, category TEXT, segment TEXT, "
            "sales REAL, profit REAL)"
        )
        connection.executemany(
            "INSERT INTO order_items VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            [
                ("A", "X", "2017-01-01", "West", "Technology", "Consumer", 100, 20),
                ("A", "X", "2017-01-01", "West", "Technology", "Consumer", 50, -5),
                ("B", "Y", "2017-02-01", "East", "Furniture", "Corporate", 50, 5),
            ],
        )
        yield connection


def test_overview_metrics(database):
    result = calculate_overview(database)
    assert result.kpis.revenue == 200
    assert result.kpis.profit == 20
    assert result.kpis.margin == 10
    assert result.kpis.orders == 2
    assert result.kpis.customers == 2
    assert result.kpis.average_order_value == 100
    assert result.kpis.loss_lines == 1
    assert len(result.monthly) == 2


def test_overview_filters(database):
    result = calculate_overview(
        database, date(2017, 1, 1), date(2017, 1, 31), region="West"
    )
    assert result.kpis.revenue == 150
    assert result.kpis.orders == 1
    assert len(result.regions) == 1
    assert result.options.regions == ["East", "West"]


def test_empty_and_literal_filters(database):
    result = calculate_overview(database, region="West' OR 1=1 --")
    assert result.kpis.revenue == 0
    assert result.kpis.margin is None
    assert result.monthly == []


def test_invalid_date_range():
    response = TestClient(app).get(
        "/api/v1/analytics/overview?start_date=2017-02-01&end_date=2017-01-01"
    )
    assert response.status_code == 422


def test_comparison_equal_days_and_filters(database):
    database.executemany(
        "INSERT INTO order_items VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
        [
            ("C", "Z", "2017-01-31", "West", "Technology", "Consumer", 20, 2),
            ("D", "Y", "2017-02-01", "West", "Technology", "Consumer", 40, 8),
        ],
    )
    result = calculate_overview(
        database, date(2017, 2, 1), date(2017, 2, 1), region="West"
    )
    comparison = result.comparison
    assert comparison.available
    assert comparison.previous_start == "2017-01-31"
    assert comparison.previous_end == "2017-01-31"
    assert comparison.changes["revenue"] == pytest.approx(100)
    assert comparison.changes["profit"] == pytest.approx(300)
    assert comparison.changes["margin"] == pytest.approx(10)
    assert comparison.changes["orders"] == 0


def test_comparison_full_history_is_unavailable(database):
    comparison = calculate_overview(database).comparison
    assert not comparison.available
    assert comparison.reason
    assert comparison.changes == {}


def test_comparison_no_previous_matching_orders(database):
    result = calculate_overview(
        database, date(2017, 2, 1), date(2017, 2, 1), region="East"
    )
    assert not result.comparison.available
    assert result.comparison.changes == {}


def test_comparison_negative_profit_baseline(database):
    database.executemany(
        "INSERT INTO order_items VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
        [
            ("C", "Z", "2017-01-31", "West", "Technology", "Consumer", 20, -2),
            ("D", "Y", "2017-02-01", "West", "Technology", "Consumer", 40, 8),
        ],
    )
    result = calculate_overview(
        database, date(2017, 2, 1), date(2017, 2, 1), region="West"
    )
    assert result.comparison.available
    assert result.comparison.changes["profit"] is None
    assert result.comparison.changes["margin"] == pytest.approx(30)


def test_comparison_outside_data_coverage(database):
    result = calculate_overview(database, date(2016, 12, 31), date(2017, 1, 1))
    assert not result.comparison.available
    assert result.comparison.changes == {}


def test_monthly_distinct_customers(database):
    result = calculate_overview(database)
    assert [point.customers for point in result.monthly] == [1, 1]

def test_monthly_series_fills_calendar_gaps(database):
    database.execute(
        "UPDATE order_items SET order_date = '2017-03-01' WHERE order_id = 'B'"
    )
    result = calculate_overview(database)
    assert [point.label for point in result.monthly] == [
        "2017-01", "2017-02", "2017-03"
    ]
    assert result.monthly[1].revenue == 0
    assert result.monthly[1].orders == 0
