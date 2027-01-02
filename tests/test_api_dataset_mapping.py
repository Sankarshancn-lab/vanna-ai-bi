"""Confirmed mapping, XLSX restrictions, atomic publication and permissions."""

import io
import json
import sqlite3
from contextlib import closing

import pytest
from fastapi.testclient import TestClient
from openpyxl import Workbook

from api import dataset_library as library
from api import dataset_mapping as mapping
from api.main import app
from config.settings import PROCESSED_COLUMNS

URL = "/api/v1/analytics/datasets"


def sample(frame):
    return frame.rename(columns={"Sales": "Revenue", "Order Date": "Transaction Date", "Profit": "Net Profit", "Product ID": "SKU"}).assign(Channel="Web")


def excel_payload(frame, *, formula=False, second=False):
    book = Workbook()
    sheet = book.active
    sheet.append(list(frame.columns))
    for row in frame.itertuples(index=False, name=None):
        sheet.append(list(row))
    if formula:
        sheet["A2"] = "=1+1"
    if second:
        book.create_sheet("Other")
    output = io.BytesIO()
    book.save(output)
    book.close()
    return output.getvalue()


def inspect(client, payload, content_type):
    return client.post(URL + "/inspect", content=payload, headers={"Content-Type": content_type})


def confirm(client, payload, content_type, fingerprint, suggested):
    return client.post(
        URL + "/mapped", content=payload,
        headers={"Content-Type": content_type, "X-Dataset-Name": "Mapped%20Retail",
                 "X-Dataset-Fingerprint": fingerprint, "X-Dataset-Mapping": json.dumps(suggested)},
    )


@pytest.mark.parametrize("format_name", ["csv", "xlsx"])
def test_renamed_retail_import(authenticated_client, auth_store, business_dataframe, format_name, monkeypatch):
    frame = sample(business_dataframe)
    payload = frame.to_csv(index=False).encode() if format_name == "csv" else excel_payload(frame)
    content_type = mapping.CSV_TYPE if format_name == "csv" else mapping.XLSX_TYPE
    inspection = inspect(authenticated_client, payload, content_type)
    assert inspection.status_code == 200, inspection.text
    info = inspection.json()
    assert len(info["columns"]) == 22
    assert info["suggestions"]["sales"] == list(frame.columns).index("Revenue")
    assert set(info["suggestions"]) == set(PROCESSED_COLUMNS)
    assert len(set(info["suggestions"].values())) == 21
    assert len(authenticated_client.get(URL).json()) == 1
    result = confirm(authenticated_client, payload, content_type, info["fingerprint"], info["suggestions"])
    assert result.status_code == 201, result.text
    entry = result.json()
    path = library.safe_path(library.library_root(auth_store.path), entry["id"])
    with closing(sqlite3.connect(path)) as conn:
        assert conn.execute("SELECT SUM(sales), SUM(profit) FROM order_items").fetchone() == (600.0, 70.0)
        assert conn.execute("SELECT postal_code FROM order_items WHERE row_id=1").fetchone()[0] == "02108"
    # A mocked model still runs through the real scoped SQL executor.
    from unittest.mock import Mock
    from src.query_service import QueryService

    engine = Mock()
    engine.generate_sql.return_value = "SELECT SUM(sales), SUM(profit) FROM order_items"
    monkeypatch.setattr("api.analyst.get_query_service", lambda: QueryService(engine))
    answer = authenticated_client.post("/api/v1/analyst/query", json={"question": "Revenue and profit?", "dataset_id": entry["id"]})
    assert answer.status_code == 200, answer.text
    assert answer.json()["dataset_id"] == entry["id"]
    assert answer.json()["result"]["rows"] == [[600.0, 70.0]]


def test_missing_ambiguous_and_duplicate_mapping(authenticated_client, business_dataframe):
    frame = sample(business_dataframe).assign(**{"Net Sales": 0})
    payload = frame.to_csv(index=False).encode()
    result = inspect(authenticated_client, payload, mapping.CSV_TYPE).json()
    assert result["suggestions"]["sales"] is None
    frame = frame.drop(columns=["Revenue", "Net Sales"])
    payload = frame.to_csv(index=False).encode()
    result = inspect(authenticated_client, payload, mapping.CSV_TYPE).json()
    assert result["suggestions"]["sales"] is None
    assert confirm(authenticated_client, payload, mapping.CSV_TYPE, result["fingerprint"], result["suggestions"]).status_code == 422
    assert confirm(authenticated_client, payload, mapping.CSV_TYPE, result["fingerprint"], {field: 0 for field in PROCESSED_COLUMNS}).status_code == 422


def test_confirmation_detects_changed_file_and_late_invalid_record(authenticated_client, auth_store, business_dataframe):
    frame = sample(business_dataframe)
    payload = frame.to_csv(index=False).encode()
    result = inspect(authenticated_client, payload, mapping.CSV_TYPE).json()
    assert confirm(authenticated_client, payload+b"\n", mapping.CSV_TYPE, result["fingerprint"], result["suggestions"]).status_code == 422
    frame.loc[2, "Revenue"] = -1
    invalid = frame.to_csv(index=False).encode()
    assert confirm(authenticated_client, invalid, mapping.CSV_TYPE, mapping.fingerprint_for(invalid, "csv", "utf-8-sig"), result["suggestions"]).status_code == 422
    assert not library.dataset_files(library.library_root(auth_store.path))


@pytest.mark.parametrize("options", [{"formula": True}, {"second": True}])
def test_unsupported_workbook(authenticated_client, business_dataframe, options):
    result = inspect(authenticated_client, excel_payload(sample(business_dataframe), **options), mapping.XLSX_TYPE)
    assert result.status_code == 422, result.text


def test_anonymous_and_csrf_rejected(authenticated_client, business_dataframe):
    payload = sample(business_dataframe).to_csv(index=False).encode()
    with TestClient(app) as guest:
        assert inspect(guest, payload, mapping.CSV_TYPE).status_code == 401
    assert authenticated_client.post(URL+"/inspect", content=payload, headers={"Content-Type": mapping.CSV_TYPE, "X-CSRF-Token": "bad"}).status_code == 403
