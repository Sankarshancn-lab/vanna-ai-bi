"""Test the service with a fake LLM and real isolated SQLite queries."""

import sqlite3
from contextlib import closing
from pathlib import Path

import pytest

from src import query_service
from src.query_service import (
    MAX_QUESTION_LENGTH,
    QueryService,
    QueryServiceError,
    open_query_service,
)
from src.sql_security import MAX_RESULT_ROWS
from src.vanna_engine import KnowledgeCorpus


class FakeGenerator:
    """Return deterministic candidates without contacting an AI server."""

    def __init__(self, response: object) -> None:
        self.response = response
        self.calls: list[tuple[str, bool]] = []

    def generate_sql(self, *, question: str, allow_llm_to_see_data: bool) -> object:
        """Record the call and return or raise the configured response."""
        self.calls.append((question, allow_llm_to_see_data))
        if isinstance(self.response, Exception):
            raise self.response
        return self.response


@pytest.fixture
def fixture_db(tmp_path: Path) -> Path:
    """Create a small, independent business database."""
    path = tmp_path / "service.db"
    with closing(sqlite3.connect(path)) as conn:
        conn.execute(
            "CREATE TABLE order_items (row_id INTEGER PRIMARY KEY, sales REAL)"
        )
        conn.executemany(
            "INSERT INTO order_items VALUES (?, ?)", [(1, 20.0), (2, 30.0)]
        )
        conn.commit()
    return path


def test_successful_query(fixture_db: Path) -> None:
    engine = FakeGenerator("SELECT SUM(sales) AS revenue FROM order_items")
    response = QueryService(engine, fixture_db).ask("  Total revenue?  ")
    assert engine.calls == [("Total revenue?", False)]
    assert response.question == "Total revenue?"
    assert response.result.columns == ("revenue",)
    assert response.result.rows == ((50.0,),)
    assert not response.result.truncated
    assert response.generation_seconds >= 0
    assert response.total_seconds >= response.generation_seconds


@pytest.mark.parametrize(
    "question", ["", "  ", "a" * (MAX_QUESTION_LENGTH + 1), "Sales?\x00", None]
)
def test_invalid_question(fixture_db: Path, question: str) -> None:
    engine = FakeGenerator("SELECT SUM(sales) FROM order_items")
    with pytest.raises(QueryServiceError) as exc:
        QueryService(engine, fixture_db).ask(question)
    assert exc.value.stage == "input"
    assert not engine.calls


@pytest.mark.parametrize("limit", [0, MAX_RESULT_ROWS + 1, True])
def test_invalid_limit(fixture_db: Path, limit: int) -> None:
    engine = FakeGenerator("SELECT SUM(sales) FROM order_items")
    with pytest.raises(QueryServiceError) as exc:
        QueryService(engine, fixture_db).ask("Revenue?", max_rows=limit)
    assert exc.value.stage == "input"
    assert not engine.calls


@pytest.mark.parametrize("candidate", [None, "", "   "])
def test_empty_generation(fixture_db: Path, candidate: object) -> None:
    with pytest.raises(QueryServiceError) as exc:
        QueryService(FakeGenerator(candidate), fixture_db).ask("Revenue?")
    assert exc.value.stage == "generation"


def test_model_unavailable(fixture_db: Path) -> None:
    engine = FakeGenerator(ConnectionError("test connection failure"))
    with pytest.raises(QueryServiceError) as exc:
        QueryService(engine, fixture_db).ask("Revenue?")
    assert exc.value.stage == "generation"


@pytest.mark.parametrize(
    "candidate",
    [
        "DELETE FROM order_items",
        "SELECT * FROM order_items; DROP TABLE order_items",
        "SELECT * FROM sqlite_schema",
        "I cannot answer that question.",
        "-- intermediate_sql\nSELECT * FROM order_items",
    ],
)
def test_reject_unsafe_generation(fixture_db: Path, candidate: str) -> None:
    original = fixture_db.read_bytes()
    with pytest.raises(QueryServiceError) as exc:
        QueryService(FakeGenerator(candidate), fixture_db).ask("Revenue?")
    assert exc.value.stage == "validation"
    assert fixture_db.read_bytes() == original


def test_invalid_column(fixture_db: Path) -> None:
    engine = FakeGenerator("SELECT unknown_column FROM order_items")
    with pytest.raises(QueryServiceError) as exc:
        QueryService(engine, fixture_db).ask("Revenue?")
    assert exc.value.stage == "execution"


def test_empty_result(fixture_db: Path) -> None:
    engine = FakeGenerator("SELECT sales FROM order_items WHERE sales > 1000")
    result = QueryService(engine, fixture_db).ask("Large sales?")
    assert result.result.rows == ()
    assert not result.result.truncated


def test_row_limit_is_preserved(fixture_db: Path) -> None:
    engine = FakeGenerator("SELECT sales FROM order_items ORDER BY row_id")
    response = QueryService(engine, fixture_db).ask("Sales?", max_rows=1)
    assert response.result.rows == ((20.0,),)
    assert response.result.truncated


def test_missing_knowledge_store(
    fixture_db: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(query_service, "DATABASE_FILE", fixture_db)
    monkeypatch.setattr(query_service, "VECTOR_ROOT", tmp_path)
    corpus = KnowledgeCorpus("schema", ("documentation",), ())
    with pytest.raises(QueryServiceError) as exc:
        open_query_service(corpus)
    assert exc.value.stage == "setup"


def test_missing_database(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(query_service, "DATABASE_FILE", tmp_path / "missing.db")
    corpus = KnowledgeCorpus("schema", ("documentation",), ())
    with pytest.raises(QueryServiceError) as exc:
        open_query_service(corpus)
    assert exc.value.stage == "setup"


def test_open_existing_store(
    fixture_db: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(query_service, "DATABASE_FILE", fixture_db)
    monkeypatch.setattr(query_service, "VECTOR_ROOT", tmp_path)
    corpus = KnowledgeCorpus("schema", ("documentation",), ())
    store = tmp_path / corpus.fingerprint
    store.mkdir()
    engine = FakeGenerator("SELECT SUM(sales) FROM order_items")

    def build(path: Path) -> FakeGenerator:
        assert path == store
        return engine

    monkeypatch.setattr(query_service, "create_engine", build)
    service = open_query_service(corpus)
    assert service.ask("Revenue?").result.rows == ((50.0,),)
