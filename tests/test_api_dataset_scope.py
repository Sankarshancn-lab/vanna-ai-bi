"""Dataset-scoped analytics and report definitions: no fallback or global mutation."""
from contextlib import contextmanager, closing
import uuid

from fastapi.testclient import TestClient

from api import dataset_library as library, overview, explorer
from api.main import app

BASE = "/api/v1/analytics"


def test_dataset_switch_reconciles_and_preserves_original(authenticated_client, auth_store, business_dataframe, tmp_path, monkeypatch):
    source = business_dataframe.copy()
    source["Sales"] = source["Sales"] * 10
    original_entry = library.create_dataset(tmp_path / "other.sqlite3", "Independent original fixture", source.to_csv(index=False).encode(), "utf-8-sig")
    original = library.safe_path(library.library_root(tmp_path / "other.sqlite3"), original_entry.id)

    @contextmanager
    def open_original():
        with closing(library.read_database(original)) as conn:
            yield conn

    monkeypatch.setattr(overview, "readonly_connection", open_original)
    monkeypatch.setattr(explorer, "readonly_connection", open_original)
    entry = library.create_dataset(auth_store.path, "Retail A", business_dataframe.to_csv(index=False).encode(), "utf-8-sig")
    another = business_dataframe.copy()
    another["Sales"] *= 2
    b = library.create_dataset(auth_store.path, "Retail B", another.to_csv(index=False).encode(), "utf-8-sig")
    before = original.read_bytes()
    for dataset_id, revenue in [(entry.id, 600), (b.id, 1200), ("superstore", 6000), (entry.id, 600)]:
        response = authenticated_client.get(BASE+"/overview", params={"dataset_id": dataset_id})
        assert response.status_code == 200, response.text
        assert response.json()["dataset_id"] == dataset_id
        assert response.json()["kpis"]["revenue"] == revenue
        response = authenticated_client.get(BASE+"/explorer", params={"dataset_id": dataset_id})
        assert response.status_code == 200, response.text
        assert response.json()["query"]["dataset_id"] == dataset_id
        assert response.json()["totals"]["revenue"] == revenue
    filtered = authenticated_client.get(BASE+"/overview", params={"dataset_id":entry.id,"region":"West"}).json()
    assert filtered["kpis"]["revenue"] == 300
    assert original.read_bytes() == before
    for route in ("overview", "explorer"):
        assert authenticated_client.get(f"{BASE}/{route}?dataset_id={uuid.uuid4()}").status_code == 404
        assert authenticated_client.get(f"{BASE}/{route}?dataset_id=../auth.sqlite3").status_code == 422
        assert authenticated_client.get(f"{BASE}/{route}?dataset_id=superstore&dataset_id={entry.id}").status_code == 422
    with TestClient(app) as guest:
        assert guest.get(f"{BASE}/overview?dataset_id={entry.id}").status_code == 401
        assert guest.get(f"{BASE}/explorer?dataset_id={entry.id}").status_code == 401


def test_dataset_report_binding_and_legacy_default(authenticated_client, auth_store, business_dataframe):
    entry = library.create_dataset(auth_store.path, "Retail reports", business_dataframe.to_csv(index=False).encode(), "utf-8-sig")
    for kind in ("overview", "explorer"):
        response = authenticated_client.post("/api/v1/reports", json={"name":kind, "definition":{"kind":kind, "query":{"dataset_id":entry.id}}})
        assert response.status_code == 201, response.text
        assert response.json()["definition"]["query"]["dataset_id"] == entry.id
    old = authenticated_client.post("/api/v1/reports", json={"name":"Legacy", "definition":{"kind":"overview", "query":{}}})
    assert old.status_code == 201, old.text
    assert old.json()["definition"]["query"]["dataset_id"] == "superstore"
    bad = authenticated_client.post("/api/v1/reports",json={"name":"Unavailable","definition":{"kind":"explorer","query":{"dataset_id":str(uuid.uuid4())}}})
    assert bad.status_code == 404
    reports = authenticated_client.get("/api/v1/reports").json()
    assert len(reports) == 3
    assert sum(item["definition"]["query"]["dataset_id"] == entry.id for item in reports) == 2
