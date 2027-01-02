"""Use actual imported databases and authenticated API requests."""
import uuid

from fastapi.testclient import TestClient

from api import dataset_library as library
from api.main import app

URL = "/api/v1/analytics/predictive"


def test_predictive_dataset_isolation_and_insufficient_history(authenticated_client, auth_store, business_dataframe):
    entries = []
    for multiplier in (1, 2):
        frame = business_dataframe.assign(Sales=business_dataframe.Sales * multiplier)
        entries.append(library.create_dataset(auth_store.path, f"Forecast {multiplier}", frame.to_csv(index=False).encode(), "utf-8-sig"))
    for entry, expected in [(entries[0], 600), (entries[1], 1200), (entries[0], 600)]:
        path = library.safe_path(library.library_root(auth_store.path), entry.id)
        before = path.read_bytes()
        response = authenticated_client.get(URL, params={"dataset_id": entry.id, "metric": "revenue", "horizon": 6})
        assert response.status_code == 200, response.text
        result = response.json()
        assert result["dataset_id"] == entry.id
        assert result["status"] == "insufficient_history"
        assert result["history"][0]["value"] == expected
        assert result["forecast"] == [] and result["anomalies"] == []
        assert authenticated_client.get(URL, params={"dataset_id": entry.id, "metric": "units"}).json()["history"][0]["value"] == 6
        assert authenticated_client.get(URL, params={"dataset_id": entry.id, "metric": "profit"}).json()["history"][0]["value"] == 70
        assert path.read_bytes() == before
    for params, status in [({"dataset_id": str(uuid.uuid4())}, 404), ({"dataset_id": "../auth.sqlite3"}, 422), ({"metric": "margin"}, 422), ({"horizon": 99}, 422)]:
        assert authenticated_client.get(URL, params=params).status_code == status
    assert authenticated_client.get(URL + f"?dataset_id={entries[0].id}&dataset_id={entries[1].id}").status_code == 422
    with TestClient(app) as guest:
        assert guest.get(URL, params={"dataset_id": entries[0].id}).status_code == 401
