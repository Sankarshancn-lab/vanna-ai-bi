"""Import validation and permissions, exercised against isolated databases."""

import sqlite3
from contextlib import closing, contextmanager

import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient

from api import dataset as dataset_api
from api import dataset_library as library
from config.settings import PROCESSED_COLUMNS
from api.main import app

URL = "/api/v1/analytics/datasets"
HEADERS = {"Content-Type": "text/csv", "X-Dataset-Name": "Test%20Retail"}


def csv_bytes(frame):
    return frame.to_csv(index=False).encode("utf-8")


def test_import_persists_exact_values_and_does_not_modify_default(
    authenticated_client, auth_store, business_dataframe, tmp_path, monkeypatch
):
    unchanged = tmp_path / "original.sqlite"
    original = business_dataframe.iloc[:1].copy()
    original.columns = PROCESSED_COLUMNS
    original.loc[:, "order_date"] = "2024-01-01"
    original.loc[:, "ship_date"] = "2024-01-04"
    with closing(sqlite3.connect(unchanged)) as connection:
        original.to_sql("order_items", connection, index=False)

    @contextmanager
    def open_original():
        with closing(library.read_database(unchanged)) as connection:
            yield connection

    monkeypatch.setattr(dataset_api, "readonly_connection", open_original)
    original_bytes = unchanged.read_bytes()
    baseline = authenticated_client.get("/api/v1/analytics/dataset")
    assert baseline.status_code == 200
    assert baseline.json()["rows"] == 1
    response = authenticated_client.post(
        URL, headers=HEADERS, content=csv_bytes(business_dataframe)
    )
    assert response.status_code == 201, response.text
    entry = response.json()
    assert (entry["name"], entry["rows"], entry["first_date"], entry["last_date"]) == (
        "Test Retail",
        3,
        "2024-01-01",
        "2024-01-05",
    )
    assert unchanged.read_bytes() == original_bytes
    assert authenticated_client.get("/api/v1/analytics/dataset").json() == baseline.json()
    root = library.library_root(auth_store.path)
    actual = library.safe_path(root, entry["id"])
    with sqlite3.connect(actual) as connection:
        assert connection.execute(
            "SELECT SUM(sales), SUM(profit), COUNT(DISTINCT order_id) FROM order_items"
        ).fetchone() == (600.0, 70.0, 2)
        assert (
            connection.execute(
                "SELECT postal_code FROM order_items WHERE row_id = 1"
            ).fetchone()[0]
            == "02108"
        )
    catalog = authenticated_client.get(URL).json()
    assert catalog[0]["original"] and catalog[0]["id"] == "superstore"
    assert catalog[1] == entry
    response = authenticated_client.get(f"{URL}/{entry['id']}")
    assert response.status_code == 200
    preview = response.json()
    assert (
        preview["rows"],
        preview["customers"],
        preview["products"],
        preview["orders"],
    ) == (3, 2, 2, 2)
    assert preview["invalid_ship_dates"] == 0
    assert response.headers["cache-control"] == "no-store"
    assert len(list(root.iterdir())) == 1


@pytest.mark.parametrize(
    ("column", "value", "message"),
    [
        ("Discount", 1.1, "discount"),
        ("Sales", float("inf"), "sales"),
        ("Sales", -1, "sales"),
        ("Sales", "1_000", "sales"),
        ("Quantity", 1.5, "quantity"),
        ("Row ID", 2, "duplicate row ID"),
        ("Order Date", "2024-02-30", "order date"),
        ("Ship Date", "12/31/2023", "shipping date"),
        ("Customer Name", "  ", "customer name"),
        ("Customer Name", "Name\u200b", "customer name"),
        ("Region", "North", "inconsistent"),
        ("Quantity", 10**15, "quantity"),
    ],
)
def test_invalid_records_leave_no_published_or_pending_file(
    authenticated_client, auth_store, business_dataframe, column, value, message
):
    # Force object dtype because these tests intentionally include malformed values.
    business_dataframe[column] = business_dataframe[column].astype(object)
    business_dataframe.loc[0, column] = value
    response = authenticated_client.post(
        URL, headers=HEADERS, content=csv_bytes(business_dataframe)
    )
    assert response.status_code == 422, response.text
    assert message in response.json()["detail"]
    assert not list(library.library_root(auth_store.path).iterdir())


def test_strict_headers_encoding_and_limits(
    authenticated_client, auth_store, business_dataframe, monkeypatch
):
    invalid = business_dataframe.drop(columns=["Profit"])
    assert (
        authenticated_client.post(
            URL, headers=HEADERS, content=csv_bytes(invalid)
        ).status_code
        == 422
    )
    assert (
        authenticated_client.post(URL, headers=HEADERS, content=b"\xff").status_code
        == 422
    )
    monkeypatch.setattr(library, "MAX_BYTES", 10)
    assert (
        authenticated_client.post(URL, headers=HEADERS, content=b"x" * 11).status_code
        == 413
    )
    assert not library.dataset_files(library.library_root(auth_store.path))


def test_shuffled_columns_iso_dates_and_windows_csv(
    authenticated_client, business_dataframe
):
    business_dataframe["Customer Name"] = "Café"
    business_dataframe["Order Date"] = ["2024-01-01", "2024-01-01", "2024-01-05"]
    business_dataframe["Ship Date"] = ["2024-01-04", "2024-01-04", "2024-01-07"]
    frame = business_dataframe.loc[:, list(reversed(business_dataframe.columns))]
    response = authenticated_client.post(
        URL,
        headers={**HEADERS, "X-Dataset-Encoding": "cp1252"},
        content=frame.to_csv(index=False).encode("cp1252"),
    )
    assert response.status_code == 201, response.text


def test_reject_non_admin_and_csrf(
    authenticated_client, auth_store, business_dataframe
):
    payload = csv_bytes(business_dataframe)
    with TestClient(app) as anon:
        assert anon.get(URL).status_code == 401
        assert anon.post(URL, headers=HEADERS, content=payload).status_code == 401
    assert (
        authenticated_client.post(
            URL, headers={**HEADERS, "X-CSRF-Token": "bad"}, content=payload
        ).status_code
        == 403
    )
    assert (
        authenticated_client.post(
            URL, headers={"Content-Type": "application/json"}, content=payload
        ).status_code
        == 415
    )
    owner = authenticated_client.get("/api/v1/auth/me").json()["user"]["id"]
    auth_store.create_user(
        owner, "datasetviewer", "Viewer", "viewer", "fixture-temporary-password-123"
    )
    with TestClient(app, headers={"Origin": "http://testserver"}) as viewer:

        def login(password):
            result = viewer.post(
                "/api/v1/auth/login",
                headers={"X-MetricLoom-Request": "1"},
                json={"username": "datasetviewer", "password": password},
            )
            assert result.status_code == 200, result.text
            viewer.headers["X-CSRF-Token"] = result.json()["csrf_token"]

        login("fixture-temporary-password-123")
        assert viewer.get(URL).status_code == 403
        assert (
            viewer.post(
                "/api/v1/auth/password",
                json={
                    "current_password": "fixture-temporary-password-123",
                    "new_password": "fixture-new-password-123",
                },
            ).status_code
            == 204
        )
        login("fixture-new-password-123")
        assert viewer.get(URL).status_code == 200
        assert viewer.post(URL, headers=HEADERS, content=payload).status_code == 403
    assert not library.dataset_files(library.library_root(auth_store.path))


def test_row_and_dataset_caps(tmp_path, business_dataframe, monkeypatch):
    identity = tmp_path / "identity.sqlite3"
    monkeypatch.setattr(library, "MAX_ROWS", 2)
    with pytest.raises(library.ImportErrorDetail, match="order-line limit"):
        library.create_dataset(
            identity, "Test", csv_bytes(business_dataframe), "utf-8-sig"
        )
    monkeypatch.setattr(library, "MAX_ROWS", 100)
    monkeypatch.setattr(library, "MAX_DATASETS", 1)
    library.create_dataset(identity, "Test", csv_bytes(business_dataframe), "utf-8-sig")
    with pytest.raises(library.ImportErrorDetail, match="library limit"):
        library.create_dataset(
            identity, "Second", csv_bytes(business_dataframe), "utf-8-sig"
        )


def test_identity_library_scope(tmp_path, business_dataframe):
    first = tmp_path / "one.sqlite3"
    second = tmp_path / "two.sqlite3"
    entry = library.create_dataset(
        first, "Test", csv_bytes(business_dataframe), "utf-8-sig"
    )
    assert len(library.catalog(first)) == 2
    assert len(library.catalog(second)) == 1
    with pytest.raises(HTTPException) as error:
        library.safe_path(library.library_root(second), entry.id)
    assert error.value.status_code == 404
    with pytest.raises(HTTPException) as error:
        library.safe_path(library.library_root(first), "../one")
    assert error.value.status_code == 404

def test_busy_upload_does_not_publish_and_lock_releases(
    authenticated_client, auth_store, business_dataframe
):
    payload = csv_bytes(business_dataframe)
    assert library.UPLOAD_LOCK.acquire(blocking=False)
    try:
        response = authenticated_client.post(URL, headers=HEADERS, content=payload)
        assert response.status_code == 429
        assert not library.dataset_files(library.library_root(auth_store.path))
    finally:
        library.UPLOAD_LOCK.release()
    response = authenticated_client.post(URL, headers=HEADERS, content=b"invalid")
    assert response.status_code == 422
    assert not library.UPLOAD_LOCK.locked()
    assert authenticated_client.post(URL, headers=HEADERS, content=payload).status_code == 201


def test_import_outcome_audited_without_upload_contents(
    authenticated_client, business_dataframe
):
    name = "Private%20fixture%20label"
    response = authenticated_client.post(
        URL, headers={**HEADERS, "X-Dataset-Name": name},
        content=csv_bytes(business_dataframe),
    )
    assert response.status_code == 201
    journal = authenticated_client.get("/api/v1/auth/audit")
    assert journal.status_code == 200
    assert any(
        row["event"] == "admin.dataset_import"
        and row["status"] == 201
        and row["request_id"] == response.headers["x-request-id"]
        for row in journal.json()["items"]
    )
    assert "Private fixture label" not in journal.text
    assert "Test Customer One" not in journal.text
