"""Read-only Explorer, dataset checks, and durable per-user report integration."""

import sqlite3
from contextlib import contextmanager
from datetime import date

import pytest
from fastapi.testclient import TestClient

from api.dataset import inspect_dataset
from api.explorer import ExplorerQuery, calculate_explorer
from api.main import app
from api.reports import MAX_REPORTS, CreateReport, ReportStore
from config.settings import PROCESSED_COLUMNS

BASE = "/api/v1/analytics"
REPORTS = "/api/v1/reports"
ORIGIN = {"Origin": "http://testserver"}


@pytest.fixture
def business_db(tmp_path, monkeypatch):
    path = tmp_path / "business.sqlite3"
    records = [
        (
            1,
            "A",
            "C1",
            "2017-01-01",
            "2017-01-03",
            "West",
            "CA",
            "Technology",
            "Phones",
            "P1",
            "Alpha",
            "Standard Class",
            100,
            2,
            0.1,
            20,
        ),
        (
            2,
            "A",
            "C1",
            "2017-01-01",
            "2017-01-03",
            "West",
            "CA",
            "Furniture",
            "Tables",
            "P2",
            "Table",
            "Standard Class",
            200,
            1,
            0.2,
            -50,
        ),
        (
            3,
            "B",
            "C2",
            "2017-02-01",
            "2017-02-06",
            "East",
            "NY",
            "Technology",
            "Phones",
            "P1",
            "Alternate",
            "Second Class",
            100,
            3,
            0,
            -10,
        ),
        (
            4,
            "C",
            "C1",
            "2017-03-01",
            "2017-03-02",
            "East",
            "NY",
            "Office Supplies",
            "Supplies",
            "P3",
            "Pen",
            "First Class",
            0,
            1,
            0.3,
            -1,
        ),
        (
            5,
            "D",
            "C3",
            "2017-07-01",
            "2017-07-01",
            "South",
            "TX",
            "Furniture",
            "Tables",
            "P2",
            "Table",
            "Same Day",
            300,
            2,
            0.1,
            20,
        ),
    ]
    types = {
        "row_id": "INTEGER",
        "sales": "REAL",
        "profit": "REAL",
        "quantity": "INTEGER",
        "discount": "REAL",
    }
    with sqlite3.connect(path) as conn:
        cols = ", ".join(f'"{c}" {types.get(c, "TEXT")}' for c in PROCESSED_COLUMNS)
        conn.execute(f"CREATE TABLE order_items ({cols})")
        values = []
        keys = (
            "row_id",
            "order_id",
            "customer_id",
            "order_date",
            "ship_date",
            "region",
            "state",
            "category",
            "sub_category",
            "product_id",
            "product_name",
            "ship_mode",
            "sales",
            "quantity",
            "discount",
            "profit",
        )
        for row in records:
            entry = dict(zip(keys, row, strict=True))
            entry.update(
                segment="Consumer",
                country="United States",
                city="Test",
                postal_code="00000",
                customer_name="Fixture",
            )
            values.append(tuple(entry[column] for column in PROCESSED_COLUMNS))
        markers = ",".join("?" for _ in PROCESSED_COLUMNS)
        conn.executemany(f"INSERT INTO order_items VALUES ({markers})", values)
        conn.execute("CREATE INDEX idx_order_date ON order_items(order_date)")

    @contextmanager
    def readonly():
        conn = sqlite3.connect(path.as_uri() + "?mode=ro", uri=True)
        try:
            yield conn
        finally:
            conn.close()

    monkeypatch.setattr("api.explorer.readonly_connection", readonly)
    monkeypatch.setattr("api.dataset.readonly_connection", readonly)
    return readonly, path


def test_explorer_scope_and_distinct_counts(business_db):
    readonly, path = business_db
    before = path.read_bytes()
    with readonly() as conn:
        data = calculate_explorer(conn, ExplorerQuery(dimension="category"))
        assert data.totals.revenue == 700
        assert data.totals.profit == -21
        assert data.totals.orders == 4 and data.totals.customers == 3
        assert sum(r.orders for r in data.rows) == 5
        assert sum(r.customers for r in data.rows) == 5
        assert data.operations.quantity == 9 and data.operations.lines == 5
        assert data.operations.ship_days == pytest.approx(2)
        assert data.operations.discount == pytest.approx(14)
        assert sum(r.revenue_share or 0 for r in data.rows) == pytest.approx(100)
    assert path.read_bytes() == before


def test_explorer_negative_profit_groups_not_line_losses(business_db):
    with business_db[0]() as conn:
        result = calculate_explorer(
            conn,
            ExplorerQuery(
                dimension="sub_category",
                metric="profit",
                direction="asc",
                loss_only=True,
            ),
        )
        assert (
            result.group_count == 3 and result.matched_groups == result.loss_groups == 2
        )
        assert [(row.key, row.profit) for row in result.rows] == [
            ("Tables", -30),
            ("Supplies", -1),
        ]
        assert result.totals.revenue == 700
        assert result.totals.loss_lines == 3
        assert result.totals.negative_profit == -61
        assert result.rows[1].margin is None


def test_filter_literal_and_empty_scope(business_db):
    with business_db[0]() as conn:
        result = calculate_explorer(
            conn,
            ExplorerQuery(
                region="West",
                start_date=date(2017, 1, 1),
                end_date=date(2017, 1, 31),
            ),
        )
        assert result.totals.revenue == 300 and result.operations.ship_days == 2
        result = calculate_explorer(conn, ExplorerQuery(region="West' OR 1=1 --"))
        assert result.rows == [] and result.matched_groups == 0
        assert result.totals.revenue == 0 and result.operations.ship_days is None


@pytest.mark.parametrize(
    "dimension,metric",
    [
        ("month", "revenue"),
        ("region", "profit"),
        ("state", "orders"),
        ("category", "margin"),
        ("sub_category", "loss_lines"),
        ("segment", "customers"),
        ("product", "quantity"),
        ("customer", "revenue"),
        ("ship_mode", "ship_days"),
    ],
)
def test_all_groups_supported(authenticated_client, business_db, dimension, metric):
    response = authenticated_client.get(
        BASE + "/explorer", params={"dimension": dimension, "metric": metric}
    )
    assert response.status_code == 200, response.text
    result = response.json()
    assert result["totals"]["revenue"] == 700
    assert result["query"]["dimension"] == dimension
    assert response.headers["cache-control"] == "no-store"
    assert result["rows"]
    if dimension == "product":
        p1 = next(r for r in result["rows"] if r["key"] == "P1")
        assert p1["label"] == "Alpha" and p1["revenue"] == 200


@pytest.mark.parametrize(
    "params",
    [
        {"dimension": "region;DROP TABLE order_items"},
        {"metric": "unknown"},
        {"limit": 101},
        {"direction": "random"},
        {"unknown": "x"},
        {"start_date": "2017-02-01", "end_date": "2017-01-01"},
    ],
)
def test_invalid_explorer_params(authenticated_client, business_db, params):
    assert (
        authenticated_client.get(BASE + "/explorer", params=params).status_code == 422
    )


def test_dataset_metadata(authenticated_client, business_db):
    response = authenticated_client.get(BASE + "/dataset")
    assert response.status_code == 200, response.text
    data = response.json()
    assert data["rows"] == 5 and data["orders"] == 4 and data["products"] == 3
    assert len(data["fields"]) == len(PROCESSED_COLUMNS)
    assert data["indexes"] == ["idx_order_date"]
    assert all(
        data[k] == 0
        for k in (
            "null_rows",
            "duplicate_row_ids",
            "invalid_ship_dates",
            "invalid_quantity",
            "invalid_discount",
        )
    )
    with sqlite3.connect(":memory:") as conn:
        conn.execute("CREATE TABLE order_items (fake TEXT)")
        with pytest.raises(ValueError):
            inspect_dataset(conn)


def report_body(kind="explorer", name="Monthly report"):
    query = {"region": "West"}
    if kind == "overview":
        query.update(
            start_date="2017-01-01",
            end_date="2017-12-30",
            month="2017-12",
            year_compare=True,
        )
    return {"name": name, "definition": {"kind": kind, "query": query}}


def test_new_endpoints_require_auth(auth_store):
    with TestClient(app) as client:
        for endpoint in (BASE + "/explorer", BASE + "/dataset", REPORTS):
            assert client.get(endpoint).status_code == 401
        assert client.post(REPORTS, json=report_body()).status_code == 401


def test_report_persists_renames_and_deletes(authenticated_client, auth_store):
    client = authenticated_client
    result = client.post(REPORTS, json=report_body("overview"))
    assert result.status_code == 201, result.text
    saved = result.json()
    assert saved["definition"]["query"]["month"] == "2017-12"
    assert result.headers["cache-control"] == "no-store"
    assert (
        client.post(REPORTS, json=report_body(name="monthly report")).status_code == 409
    )
    owner = client.get("/api/v1/auth/me").json()["user"]["id"]
    store = ReportStore(auth_store.path)
    assert store.path != auth_store.path
    assert store.list(owner)[0].id == saved["id"]
    path = REPORTS + "/" + saved["id"]
    assert client.patch(path, json={"name": "Renamed"}).json()["name"] == "Renamed"
    assert client.delete(path).status_code == 204
    assert client.get(REPORTS).json() == []


def test_report_owner_isolation_and_csrf(authenticated_client, auth_store):
    admin = authenticated_client
    owner = admin.get("/api/v1/auth/me").json()["user"]["id"]
    viewer = auth_store.create_user(
        owner, "reportviewer", "Viewer", "viewer", "fixture-temporary-password-123"
    )
    assert viewer.must_change_password
    rid = admin.post(REPORTS, json=report_body()).json()["id"]
    with TestClient(app, headers=ORIGIN) as other:

        def login(password):
            response = other.post(
                "/api/v1/auth/login",
                headers={"X-MetricLoom-Request": "1"},
                json={"username": "reportviewer", "password": password},
            )
            assert response.status_code == 200, response.text
            other.headers["X-CSRF-Token"] = response.json()["csrf_token"]

        login("fixture-temporary-password-123")
        assert other.get(REPORTS).status_code == 403
        assert (
            other.post(
                "/api/v1/auth/password",
                json={
                    "current_password": "fixture-temporary-password-123",
                    "new_password": "fixture-new-password-123",
                },
            ).status_code
            == 204
        )
        login("fixture-new-password-123")
        assert other.get(REPORTS).json() == []
        assert (
            other.patch(REPORTS + "/" + rid, json={"name": "Stolen"}).status_code == 404
        )
        assert other.delete(REPORTS + "/" + rid).status_code == 404
        assert (
            other.post(
                REPORTS, headers={"X-CSRF-Token": "bad"}, json=report_body()
            ).status_code
            == 403
        )
        assert other.post(REPORTS, json=report_body()).status_code == 201
        assert len(other.get(REPORTS).json()) == 1
    assert len(admin.get(REPORTS).json()) == 1


def test_report_limits_and_invalid_definition(authenticated_client, monkeypatch):
    assert MAX_REPORTS == 100
    monkeypatch.setattr("api.reports.MAX_REPORTS", 1)
    client = authenticated_client
    invalid = report_body()
    invalid["definition"]["query"]["sql"] = "SELECT *"
    assert client.post(REPORTS, json=invalid).status_code == 422
    invalid = report_body("overview")
    invalid["definition"]["query"]["month"] = "2018-01"
    assert client.post(REPORTS, json=invalid).status_code == 422
    assert client.post(REPORTS, json=report_body()).status_code == 201
    assert client.post(REPORTS, json=report_body(name="Second")).status_code == 409


def test_report_store_refuses_foreign_database(tmp_path):
    identity = tmp_path / "auth.sqlite3"
    other = tmp_path / "auth.reports.sqlite3"
    with sqlite3.connect(other) as conn:
        conn.execute("CREATE TABLE unrelated (value TEXT)")
    from api.auth.security import AuthError

    with pytest.raises(AuthError):
        ReportStore(identity)
    with sqlite3.connect(other) as conn:
        assert conn.execute("SELECT name FROM sqlite_master").fetchall() == [
            ("unrelated",)
        ]


def test_report_model_rejects_unknown_kind():
    with pytest.raises(ValueError):
        CreateReport.model_validate(
            {"name": "Bad", "definition": {"kind": "sql", "query": {}}}
        )
