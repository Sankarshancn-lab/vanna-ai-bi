"""Confirmed retail column mapping for bounded CSV and single-sheet XLSX imports."""

from __future__ import annotations

import csv
import hashlib
import io
import json
import re
import sqlite3
import zipfile
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import date, datetime
from pathlib import Path
from urllib.parse import unquote
from xml.etree import ElementTree as ET

from config.settings import PROCESSED_COLUMNS
from fastapi import APIRouter, HTTPException, Request
from openpyxl import load_workbook
from openpyxl.utils.cell import column_index_from_string
from starlette.concurrency import run_in_threadpool

from api.auth.routes import Store, _admin
from api.dataset_library import (
    MAX_BYTES,
    MAX_ROWS,
    UPLOAD_LOCK,
    DatasetEntry,
    ImportErrorDetail,
    date_value,
    normalize_rows,
    publish_dataset,
)

router = APIRouter(prefix="/api/v1/analytics/datasets", tags=["Dataset mapping"])
CSV_TYPE = "text/csv"
XLSX_TYPE = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
MAX_COLUMNS = 128
MAX_XLSX_BYTES = 64 * 1024 * 1024
MAX_XML_BYTES = 32 * 1024 * 1024
MAX_ZIP_ENTRIES = 256
PREVIEW_ROWS = 5
ALIASES = {
    "row_id": ("line id", "row number", "line number", "record id"),
    "order_id": ("transaction id", "order number", "invoice id", "invoice number"),
    "order_date": ("transaction date", "sales date", "purchase date", "invoice date"),
    "ship_date": ("shipping date", "dispatch date", "shipment date"),
    "ship_mode": ("shipping mode", "shipping method", "delivery method"),
    "customer_id": ("client id", "customer code", "client code"),
    "customer_name": ("client name", "buyer name"),
    "segment": ("customer segment", "client segment"),
    "country": ("country name",),
    "city": ("city name",),
    "state": ("state name", "province"),
    "postal_code": ("zip code", "zipcode", "postcode", "pin code"),
    "region": ("sales region", "territory"),
    "product_id": ("product code", "sku", "item code", "item id"),
    "category": ("product category", "department"),
    "sub_category": ("subcategory", "product subcategory", "product sub category"),
    "product_name": ("item name", "product description"),
    "sales": ("revenue", "sales amount", "net sales", "line revenue"),
    "quantity": ("units sold", "units", "qty"),
    "discount": ("discount rate", "discount fraction"),
    "profit": ("net profit", "line profit", "profit amount"),
}
CELL = re.compile(r"([A-Z]{1,3})([1-9][0-9]{0,5})")
HEX = re.compile(r"[a-f0-9]{64}")


def key(value: str) -> str:
    return re.sub(r"[^a-z0-9]", "", value.casefold())


def suggest(headers: list[str]) -> dict[str, int | None]:
    """Exact normalized names first, then one unambiguous curated alias."""
    keys = [key(header) for header in headers]
    result: dict[str, int | None] = {}
    for field in PROCESSED_COLUMNS:
        exact = [i for i, header in enumerate(keys) if header == key(field)]
        aliases = {key(value) for value in ALIASES.get(field, ())}
        candidates = exact or [i for i, header in enumerate(keys) if header in aliases]
        result[field] = candidates[0] if len(candidates) == 1 else None
    # Never propose reusing the same source for two business fields.
    return {
        field: index if index is not None and list(result.values()).count(index) == 1 else None
        for field, index in result.items()
    }


def checked_header(row: list[str]) -> list[str]:
    if not 1 <= len(row) <= MAX_COLUMNS:
        raise ImportErrorDetail("Use 1–128 source columns.")
    if any(
        not value.strip() or len(value) > 100 or not value.isprintable()
        for value in row
    ):
        raise ImportErrorDetail(
            "First row must contain nonempty printable column names (max 100 characters)."
        )
    if len({value.strip().casefold() for value in row}) != len(row):
        raise ImportErrorDetail("Duplicate column names are not allowed.")
    return row


def cell_text(value: object) -> str:
    if value is None:
        return ""
    if isinstance(value, datetime):
        if value.time() != datetime.min.time():
            raise ImportErrorDetail("Excel date/time cells must contain dates without times.")
        return value.date().isoformat()
    if isinstance(value, date):
        return value.isoformat()
    if type(value) in {str, int, float}:
        return str(value)
    raise ImportErrorDetail("Unsupported Excel cell type. Use text, dates or numbers.")


def validate_xlsx(payload: bytes) -> None:
    """Reject oversized, external, formula-bearing and active-content workbooks."""
    try:
        with zipfile.ZipFile(io.BytesIO(payload)) as archive:
            entries = archive.infolist()
            if (
                len(entries) > MAX_ZIP_ENTRIES
                or sum(e.file_size for e in entries) > MAX_XLSX_BYTES
                or len({e.filename for e in entries}) != len(entries)
            ):
                raise ImportErrorDetail("Excel workbook exceeds expanded size or entry limits.")
            if (
                "[Content_Types].xml" not in archive.namelist()
                or "xl/workbook.xml" not in archive.namelist()
            ):
                raise ImportErrorDetail("Select a standard .xlsx workbook.")
            for entry in entries:
                name = entry.filename
                lower = name.casefold()
                if (
                    entry.flag_bits & 1
                    or entry.file_size > MAX_XML_BYTES
                    or entry.compress_type not in {zipfile.ZIP_STORED, zipfile.ZIP_DEFLATED}
                    or name.startswith(("/", "\\"))
                    or "\\" in name
                    or ".." in name.split("/")
                    or any(
                        part in lower for part in (
                            "vbaproject", "externallinks/", "embeddings/",
                            "activex/", "connections.xml",
                        )
                    )
                ):
                    raise ImportErrorDetail("Excel workbook contains unsupported or active content.")
                if not lower.endswith((".xml", ".rels")):
                    continue
                data = archive.read(entry)
                # XML must be UTF-8 and may not contain DTD/entity declarations.
                data.decode("utf-8-sig", errors="strict")
                if b"\x00" in data or b"<!DOCTYPE" in data or b"<!ENTITY" in data:
                    raise ImportErrorDetail("Excel XML contains unsupported declarations.")
                if lower.endswith(".rels"):
                    for rel in ET.fromstring(data):
                        if rel.get("TargetMode", "").casefold() == "external":
                            raise ImportErrorDetail("External workbook links are not supported.")
                        if rel.get("Type", "").endswith("/worksheet"):
                            target = rel.get("Target", "")
                            if not re.fullmatch(
                                r"(?:/xl/)?worksheets/[A-Za-z0-9_.-]+\.xml", target
                            ):
                                raise ImportErrorDetail("Unsupported worksheet location.")
                if name == "[Content_Types].xml":
                    types = ET.fromstring(data)
                    if any(
                        "macroenabled" in item.get("ContentType", "").casefold()
                        for item in types
                    ):
                        raise ImportErrorDetail("Macro-enabled workbooks are not supported.")
                if lower.startswith("xl/worksheets/") and lower.endswith(".xml"):
                    # Actual cell coordinates are checked, independently of the
                    # workbook's claimed dimensions. Never evaluate formulas.
                    for _, elem in ET.iterparse(io.BytesIO(data), events=("end",)):
                        tag = elem.tag.rsplit("}", 1)[-1]
                        if tag == "f":
                            raise ImportErrorDetail("Formula cells are not supported. Paste values before uploading.")
                        if tag == "row":
                            number = elem.get("r", "")
                            if (
                                not re.fullmatch(r"[1-9][0-9]{0,5}", number)
                                or int(number) > MAX_ROWS + 1
                            ):
                                raise ImportErrorDetail("Excel row limit exceeded or invalid row index.")
                        if tag == "c":
                            match = CELL.fullmatch(elem.get("r", ""))
                            if (
                                not match
                                or int(match[2]) > MAX_ROWS + 1
                                or column_index_from_string(match[1]) > MAX_COLUMNS
                                or elem.get("t") == "e"
                            ):
                                raise ImportErrorDetail("Excel cell exceeds limits or contains an error.")
                        elem.clear()
    except ImportErrorDetail:
        raise
    except (OSError, ValueError, RuntimeError, zipfile.BadZipFile, ET.ParseError, UnicodeError) as exc:
        raise ImportErrorDetail("Invalid or unsupported Excel workbook.") from exc


@contextmanager
def open_table(payload: bytes, format_name: str, encoding: str):
    """Yield header and streaming records, closing the underlying source."""
    if not payload or len(payload) > MAX_BYTES:
        raise ImportErrorDetail("File must be nonempty and no larger than 16 MiB.")
    if format_name == "csv":
        if encoding not in {"utf-8-sig", "cp1252"}:
            raise ImportErrorDetail("Select UTF-8 or Windows-1252 encoding.")
        try:
            decoded = payload.decode(encoding, errors="strict")
            reader = csv.reader(io.StringIO(decoded, newline=""), strict=True)
            header = checked_header(next(reader, []))
            yield header, reader
        except (UnicodeError, csv.Error) as exc:
            raise ImportErrorDetail("Invalid CSV encoding, quoting or field length.") from exc
        return
    if format_name != "xlsx":
        raise ImportErrorDetail("Choose CSV or XLSX.")
    validate_xlsx(payload)
    try:
        workbook = load_workbook(
            io.BytesIO(payload), read_only=True, data_only=False, keep_links=False
        )
    except Exception as exc:
        raise ImportErrorDetail("Excel workbook could not be opened.") from exc
    try:
        if (
            len(workbook.sheetnames) != 1
            or len(workbook.worksheets) != 1
            or workbook.worksheets[0].sheet_state != "visible"
        ):
            raise ImportErrorDetail("Use an XLSX workbook with exactly one visible worksheet.")
        sheet = workbook.worksheets[0]
        if (
            (sheet.max_column or 0) > MAX_COLUMNS
            or (sheet.max_row or 0) > MAX_ROWS + 1
        ):
            raise ImportErrorDetail("Excel worksheet dimensions exceed import limits.")
        # Ignore understated dimension metadata. Actual coordinates were checked
        # during ZIP/XML preflight, so hidden trailing records cannot be skipped.
        sheet.reset_dimensions()

        def records() -> Iterator[list[str]]:
            try:
                for index, row in enumerate(sheet.iter_rows(), start=1):
                    if index > MAX_ROWS + 1 or len(row) > MAX_COLUMNS:
                        raise ImportErrorDetail("Excel record exceeds import limits.")
                    if any(cell.data_type in {"f", "e"} for cell in row):
                        raise ImportErrorDetail("Formula or error cells are not supported.")
                    yield [cell_text(cell.value) for cell in row]
            except ImportErrorDetail:
                raise
            except Exception as exc:
                raise ImportErrorDetail("Excel worksheet could not be read.") from exc
        iterator = records()
        header = checked_header(next(iterator, []))
        width = len(header)

        def padded_rows():
            for row in iterator:
                if len(row) > width:
                    raise ImportErrorDetail("Excel record has more fields than its header.")
                yield row + [""] * (width - len(row))

        yield header, padded_rows()
    finally:
        workbook.close()


def infer_type(values: list[str]) -> str:
    present = [value for value in values if value.strip()]
    if not present:
        return "empty"
    try:
        for value in present:
            date_value(value.strip())
        return "date"
    except ValueError:
        pass
    if all(re.fullmatch(r"[+-]?[0-9]+", value.strip()) for value in present):
        return "integer"
    if all(
        re.fullmatch(
            r"[+-]?(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)(?:[eE][+-]?[0-9]+)?",
            value.strip(),
        )
        for value in present
    ):
        return "number"
    return "text"


def fingerprint_for(payload: bytes, format_name: str, encoding: str) -> str:
    # Bind the reviewed bytes AND their interpreted format/encoding.
    digest = hashlib.sha256((format_name + "\0" + encoding + "\0").encode("ascii"))
    digest.update(payload)
    return digest.hexdigest()


def inspect_upload(payload: bytes, format_name: str, encoding: str) -> dict:
    with open_table(payload, format_name, encoding) as (header, rows):
        sample = []
        for row in rows:
            if len(row) != len(header):
                raise ImportErrorDetail("Sample record has the wrong number of fields.")
            if any(len(value) > 2048 for value in row):
                raise ImportErrorDetail("Cell value exceeds the 2,048-character limit.")
            sample.append(row)
            if len(sample) == PREVIEW_ROWS:
                break
        if not sample:
            raise ImportErrorDetail("Dataset contains no order lines.")
        return {
            "fingerprint": fingerprint_for(payload, format_name, encoding),
            "format": format_name,
            "columns": [
                {"name": name, "type": infer_type([row[i] for row in sample])}
                for i, name in enumerate(header)
            ],
            "suggestions": suggest(header),
            "preview": [[value[:120] for value in row] for row in sample],
        }


def unique_object(pairs):
    result = {}
    for name, value in pairs:
        if name in result:
            raise ValueError("Duplicate mapping key.")
        result[name] = value
    return result


def confirm_mapping(mapping: object, width: int) -> dict[str, int]:
    if (
        not isinstance(mapping, dict)
        or set(mapping) != set(PROCESSED_COLUMNS)
        or any(type(index) is not int or not 0 <= index < width for index in mapping.values())
        or len(set(mapping.values())) != len(PROCESSED_COLUMNS)
    ):
        raise ImportErrorDetail("Map all 21 required fields to distinct source columns.")
    return mapping


def mapped_import(
    identity: Path,
    name: str,
    payload: bytes,
    format_name: str,
    encoding: str,
    fingerprint: str,
    mapping: object,
) -> DatasetEntry:
    if (
        not HEX.fullmatch(fingerprint)
        or fingerprint_for(payload, format_name, encoding) != fingerprint
    ):
        raise ImportErrorDetail("File changed after inspection. Inspect it again.")
    with open_table(payload, format_name, encoding) as (header, rows):
        positions = confirm_mapping(mapping, len(header))
        return publish_dataset(identity, name, normalize_rows(rows, positions, len(header)))


def file_format(request: Request) -> tuple[str, str]:
    mime = request.headers.get("content-type", "").split(";")[0].strip().lower()
    encoding = request.headers.get("x-dataset-encoding", "utf-8-sig")
    if mime == CSV_TYPE:
        if encoding not in {"utf-8-sig", "cp1252"}:
            raise HTTPException(422, "Select UTF-8 or Windows-1252 encoding.")
        return "csv", encoding
    if mime == XLSX_TYPE:
        return "xlsx", "utf-8-sig"
    raise HTTPException(415, "Choose CSV or XLSX.")


async def bounded_body(request: Request) -> bytes:
    body = bytearray()
    async for chunk in request.stream():
        if len(body) + len(chunk) > MAX_BYTES:
            raise HTTPException(413, "File exceeds the 16 MiB upload limit.")
        body.extend(chunk)
    return bytes(body)


@router.post("/inspect")
async def inspect_mapping(request: Request, store: Store):
    _admin(request, store, mutate=True)
    format_name, encoding = file_format(request)
    if not UPLOAD_LOCK.acquire(blocking=False):
        raise HTTPException(429, "Another import is in progress. Retry shortly.")
    try:
        payload = await bounded_body(request)
        _admin(request, store, mutate=True)
        return await run_in_threadpool(inspect_upload, payload, format_name, encoding)
    except ImportErrorDetail as exc:
        raise HTTPException(422, str(exc)) from exc
    finally:
        UPLOAD_LOCK.release()


@router.post("/mapped", status_code=201, response_model=DatasetEntry)
async def import_mapped(request: Request, store: Store):
    _admin(request, store, mutate=True)
    format_name, encoding = file_format(request)
    raw_name = request.headers.get("x-dataset-name", "")
    raw_mapping = request.headers.get("x-dataset-mapping", "")
    fingerprint = request.headers.get("x-dataset-fingerprint", "")
    if len(raw_name) > 1000 or len(raw_mapping) > 4096 or not HEX.fullmatch(fingerprint):
        raise HTTPException(422, "Invalid import confirmation. Inspect the file again.")
    try:
        name = unquote(raw_name, errors="strict")
        mapping = json.loads(raw_mapping, object_pairs_hook=unique_object)
    except (ValueError, UnicodeError, RecursionError) as exc:
        raise HTTPException(422, "Invalid import confirmation.") from exc
    if not name.strip() or len(name) > 80 or not name.isprintable():
        raise HTTPException(422, "Dataset name must be 1–80 printable characters.")
    if not UPLOAD_LOCK.acquire(blocking=False):
        raise HTTPException(429, "Another import is in progress. Retry shortly.")
    try:
        payload = await bounded_body(request)
        _admin(request, store, mutate=True)
        return await run_in_threadpool(
            mapped_import, store.path, name, payload, format_name,
            encoding, fingerprint, mapping,
        )
    except ImportErrorDetail as exc:
        raise HTTPException(422, str(exc)) from exc
    except (OSError, sqlite3.Error) as exc:
        raise HTTPException(503, "Dataset import storage is unavailable.") from exc
    finally:
        UPLOAD_LOCK.release()
