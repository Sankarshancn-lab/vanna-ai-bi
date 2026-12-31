"""API integration tests for the AI Analyst."""

from unittest.mock import Mock

from api.analyst import QUERY_LOCK
from src.query_service import BusinessQueryResult, QueryServiceError
from src.sql_security import QueryResult


def test_successful_query(authenticated_client, monkeypatch):
    service = Mock()

    service.ask.return_value = BusinessQueryResult(
        question="What is the total revenue?",
        sql="SELECT SUM(sales) FROM order_items",
        result=QueryResult(
            columns=("total_revenue",),
            rows=((1234.56,),),
            truncated=False,
            elapsed_seconds=0.01,
        ),
        generation_seconds=0.5,
        total_seconds=0.51,
    )

    monkeypatch.setattr(
        "api.analyst.get_query_service",
        lambda: service,
    )

    response = authenticated_client.post(
        "/api/v1/analyst/query",
        json={"question": "What is the total revenue?"},
    )

    assert response.status_code == 200
    assert response.json()["status"] == "success"
    assert response.json()["result"]["rows"] == [[1234.56]]


def test_empty_question(authenticated_client):
    response = authenticated_client.post(
        "/api/v1/analyst/query",
        json={"question": ""},
    )

    assert response.status_code == 422


def test_invalid_row_limit(authenticated_client):
    response = authenticated_client.post(
        "/api/v1/analyst/query",
        json={
            "question": "Show revenue",
            "max_rows": 1001,
        },
    )

    assert response.status_code == 422


def test_rejected_sql(authenticated_client, monkeypatch):
    service = Mock()

    service.ask.side_effect = QueryServiceError(
        "validation",
        "Generated SQL was rejected.",
    )

    monkeypatch.setattr(
        "api.analyst.get_query_service",
        lambda: service,
    )

    response = authenticated_client.post(
        "/api/v1/analyst/query",
        json={"question": "Test rejected SQL"},
    )

    assert response.status_code == 422
    assert response.json()["detail"]["code"] == "validation"


def test_model_unavailable(authenticated_client, monkeypatch):
    service = Mock()

    service.ask.side_effect = QueryServiceError(
        "generation",
        "SQL generation failed.",
    )

    monkeypatch.setattr(
        "api.analyst.get_query_service",
        lambda: service,
    )

    response = authenticated_client.post(
        "/api/v1/analyst/query",
        json={"question": "Show revenue"},
    )

    assert response.status_code == 503


def test_analyst_busy(authenticated_client):
    QUERY_LOCK.acquire()

    try:
        response = authenticated_client.post(
            "/api/v1/analyst/query",
            json={"question": "Show revenue"},
        )

        assert response.status_code == 429

    finally:
        QUERY_LOCK.release()
