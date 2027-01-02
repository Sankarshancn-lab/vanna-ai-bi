"""Exercise dataset-specific SQL execution using a fake model and real SQLite."""
import uuid
from unittest.mock import Mock

from fastapi.testclient import TestClient

from api import dataset_library as library
from api.main import app
from src.query_service import QueryService
from src.vanna_engine import neutralize_documentation

URL = "/api/v1/analyst/query"
QUESTION = "What is the total revenue?"


def test_selected_database_never_falls_back(authenticated_client, auth_store, business_dataframe, tmp_path, monkeypatch):
    original = library.create_dataset(tmp_path / "original.sqlite3", "Original fixture", business_dataframe.assign(Sales=business_dataframe.Sales * 10).to_csv(index=False).encode(), "utf-8-sig")
    original_path = library.safe_path(library.library_root(tmp_path / "original.sqlite3"), original.id)
    entries = [library.create_dataset(auth_store.path, f"Retail {multiplier}", business_dataframe.assign(Sales=business_dataframe.Sales * multiplier).to_csv(index=False).encode(), "utf-8-sig") for multiplier in (1, 2)]
    engine = Mock()
    engine.generate_sql.return_value = "SELECT SUM(sales) FROM order_items"
    service = QueryService(engine, original_path)
    monkeypatch.setattr("api.analyst.get_query_service", lambda: service)
    before = original_path.read_bytes()
    for dataset_id, revenue in [(entries[0].id, 600), (entries[1].id, 1200), ("superstore", 6000), (entries[0].id, 600)]:
        result = authenticated_client.post(URL, json={"question": QUESTION, "dataset_id": dataset_id})
        assert result.status_code == 200, result.text
        assert result.json()["dataset_id"] == dataset_id
        assert result.json()["result"]["rows"] == [[revenue]]
        assert result.json()["question"] == QUESTION
        assert engine.generate_sql.call_args.kwargs["allow_llm_to_see_data"] is False
        if dataset_id != "superstore":
            prompt = engine.generate_sql.call_args.kwargs["question"]
            assert dataset_id in prompt and "2024-01-01" in prompt
            assert "Test Customer" not in prompt
    assert original_path.read_bytes() == before
    count = engine.generate_sql.call_count
    for data, status in [({"dataset_id": str(uuid.uuid4())}, 404), ({"dataset_id": "../auth.sqlite3"}, 422), ({"database_path": str(original_path)}, 422)]:
        assert authenticated_client.post(URL, json={"question": QUESTION, **data}).status_code == status
    assert authenticated_client.post(URL + "?dataset_id=superstore", json={"question": QUESTION, "dataset_id": entries[0].id}).status_code == 422
    assert engine.generate_sql.call_count == count
    engine.generate_sql.return_value = "SELECT name FROM dataset_metadata"
    assert authenticated_client.post(URL, json={"question": QUESTION, "dataset_id": entries[0].id}).status_code == 422
    with TestClient(app) as guest:
        assert guest.post(URL, json={"question": QUESTION, "dataset_id": entries[0].id}).status_code == 401


def test_vector_retrieval_neutralizes_fixed_dimension_values():
    docs = ["The region column contains Central, East, South and West.", "Total revenue means SUM(sales)."]
    result = neutralize_documentation(docs)
    assert "West" not in result[0]
    assert result[1] == docs[1]
    assert "West" in docs[0]


def test_concurrent_service_contexts_are_independent(tmp_path, business_dataframe):
    from concurrent.futures import ThreadPoolExecutor

    identity = tmp_path / "fixture.sqlite3"
    paths = []
    for multiplier in (1, 2):
        frame = business_dataframe.assign(Sales=business_dataframe.Sales * multiplier)
        entry = library.create_dataset(identity, f"Retail {multiplier}", frame.to_csv(index=False).encode(), "utf-8-sig")
        paths.append(library.safe_path(library.library_root(identity), entry.id))
    engine = Mock()
    engine.generate_sql.return_value = "SELECT SUM(sales) FROM order_items"
    service = QueryService(engine, paths[0])
    scoped = [service.for_dataset(path, f"Selected dataset {i}") for i, path in enumerate(paths)]
    with ThreadPoolExecutor(max_workers=2) as workers:
        rows = list(workers.map(lambda scope: scope.ask(QUESTION).result.rows, scoped))
    assert rows == [((600.0,),), ((1200.0,),)]
    assert service.ask(QUESTION).result.rows == ((600.0,),)
