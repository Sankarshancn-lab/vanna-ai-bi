"""Immutable, workspace-scoped CSV imports. Imports never activate a dataset."""

from __future__ import annotations

import csv
import io
import math
import os
import re
import sqlite3
import threading
import uuid
from collections.abc import Iterable, Iterator
from contextlib import closing
from datetime import datetime
from pathlib import Path
from urllib.parse import unquote

from config.settings import EXPECTED_COLUMNS, PROCESSED_COLUMNS
from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel
from starlette.concurrency import run_in_threadpool

from api.auth.routes import Store, _admin, require_workspace_user
from api.dataset import DatasetInfo, inspect_dataset

router = APIRouter(prefix="/api/v1/analytics/datasets", tags=["Dataset library"])
MAX_BYTES = 16 * 1024 * 1024
MAX_ROWS = 100_000
MAX_DATASETS = 12
ORIGINAL_ID = "superstore"
LOCK = threading.Lock()
UPLOAD_LOCK = threading.Lock()
INTEGER_FIELDS = {"row_id", "quantity"}
REAL_FIELDS = {"sales", "discount", "profit"}
DATE_FIELDS = {"order_date", "ship_date"}
ORDER_FIELDS = (
    "customer_id",
    "order_date",
    "ship_date",
    "ship_mode",
    "segment",
    "country",
    "city",
    "state",
    "postal_code",
    "region",
)
INDEXES = {
    "order_id": ("order_id",),
    "order_date": ("order_date",),
    "customer_id": ("customer_id",),
    "product_id": ("product_id",),
    "region_segment": ("region", "segment"),
    "category_subcategory": ("category", "sub_category"),
}
MAPPING = {
    name: name.lower().replace(" ", "_").replace("-", "_") for name in EXPECTED_COLUMNS
}
DECIMAL = re.compile(r"[+-]?(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)(?:[eE][+-]?[0-9]+)?")


class ImportErrorDetail(ValueError):
    """Controlled, non-data-bearing validation errors."""


class DatasetEntry(BaseModel):
    id: str
    name: str
    rows: int | None
    first_date: str | None
    last_date: str | None
    original: bool


def library_root(identity: Path) -> Path:
    path = identity.with_name(identity.stem + ".datasets")
    if path.is_symlink() or (path.exists() and not path.is_dir()):
        raise OSError("Invalid dataset library.")
    return path


def valid_id(value: str) -> bool:
    try:
        return str(uuid.UUID(value)) == value
    except ValueError:
        return False


def dataset_files(root: Path) -> list[Path]:
    if not root.exists():
        return []
    return sorted(p for p in root.glob("*.sqlite3") if valid_id(p.stem))


def safe_path(root: Path, identifier: str) -> Path:
    if not valid_id(identifier):
        raise HTTPException(404, "Dataset not found.")
    path = root / f"{identifier}.sqlite3"
    if path.is_symlink() or not path.is_file():
        raise HTTPException(404, "Dataset not found.")
    return path


def read_database(path: Path) -> sqlite3.Connection:
    connection = sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True)
    try:
        connection.execute("PRAGMA query_only = ON")
        connection.execute("PRAGMA trusted_schema = OFF")
        return connection
    except BaseException:
        connection.close()
        raise


def read_entry(path: Path) -> DatasetEntry:
    if path.is_symlink():
        raise OSError("Invalid dataset file.")
    with closing(read_database(path)) as connection:
        row = connection.execute(
            "SELECT name, rows, first_date, last_date FROM dataset_metadata"
        ).fetchone()
        if row is None:
            raise OSError("Invalid dataset metadata.")
        return DatasetEntry(
            id=path.stem,
            name=row[0],
            rows=row[1],
            first_date=row[2],
            last_date=row[3],
            original=False,
        )


def catalog(identity: Path) -> list[DatasetEntry]:
    original = DatasetEntry(
        id=ORIGINAL_ID,
        name="Original Superstore",
        rows=None,
        first_date=None,
        last_date=None,
        original=True,
    )
    root = library_root(identity)
    return [original, *(read_entry(path) for path in dataset_files(root))]


def date_value(text: str) -> str:
    if re.fullmatch(r"\d{4}-\d{2}-\d{2}", text):
        fmt = "%Y-%m-%d"
    elif re.fullmatch(r"\d{1,2}/\d{1,2}/\d{4}", text):
        fmt = "%m/%d/%Y"
    else:
        raise ValueError
    return datetime.strptime(text, fmt).date().isoformat()


def normalize_cell(field: str, value: str) -> str | float | int:
    if not value.strip() or len(value) > 2048 or not value.isprintable():
        raise ValueError
    if field in DATE_FIELDS:
        return date_value(value.strip())
    if field in INTEGER_FIELDS:
        if not re.fullmatch(r"[0-9]+", value.strip()):
            raise ValueError
        result = int(value)
        limit = 9_007_199_254_740_991 if field == "row_id" else 1_000_000_000
        if not 1 <= result <= limit:
            raise ValueError
        return result
    if field in REAL_FIELDS:
        if not DECIMAL.fullmatch(value.strip()):
            raise ValueError
        result = float(value)
        if not math.isfinite(result) or abs(result) > 1e12:
            raise ValueError
        if (field == "sales" and result <= 0) or (
            field == "discount" and not 0 <= result <= 1
        ):
            raise ValueError
        return result
    return value


def parse_csv(payload: bytes, encoding: str):
    """Yield canonical tuples in the existing SQL schema order."""
    if not payload or len(payload) > MAX_BYTES:
        raise ImportErrorDetail("CSV must be nonempty and no larger than 16 MiB.")
    try:
        decoded = payload.decode(encoding, errors="strict")
    except UnicodeError as exc:
        raise ImportErrorDetail(
            "CSV encoding does not match the selected encoding."
        ) from exc
    if set(MAPPING.values()) != set(PROCESSED_COLUMNS):
        raise RuntimeError("Unexpected application schema.")
    reader = csv.reader(io.StringIO(decoded, newline=""), strict=True)
    try:
        header = next(reader, [])
        if len(header) != len(EXPECTED_COLUMNS) or set(header) != set(EXPECTED_COLUMNS):
            raise ImportErrorDetail(
                "CSV must contain exactly the 21 original Superstore column names, "
                "with no duplicates or extra fields."
            )
        positions = {MAPPING[name]: index for index, name in enumerate(header)}
        yield from normalize_rows(reader, positions, len(header))
    except csv.Error as exc:
        raise ImportErrorDetail(
            "Malformed CSV; check quoting and field lengths."
        ) from exc


def normalize_rows(
    rows: Iterable[list[str]], positions: dict[str, int], width: int
) -> Iterator[tuple[str | float | int, ...]]:
    """Validate a complete canonical mapping and each record without inventing data."""
    seen_ids: set[int] = set()
    order_details: dict[str, tuple] = {}
    count = 0
    for count, row in enumerate(rows, start=1):
        if count > MAX_ROWS:
            raise ImportErrorDetail("Dataset exceeds the 100,000 order-line limit.")
        if len(row) != width:
            raise ImportErrorDetail(f"Record {count}: wrong number of fields.")
        values = {}
        for field in PROCESSED_COLUMNS:
            try:
                values[field] = normalize_cell(field, row[positions[field]])
            except (ValueError, OverflowError) as exc:
                raise ImportErrorDetail(
                    f"Record {count}: invalid {field.replace('_', ' ')}."
                ) from exc
        if values["row_id"] in seen_ids:
            raise ImportErrorDetail(f"Record {count}: duplicate row ID.")
        seen_ids.add(values["row_id"])
        if values["ship_date"] < values["order_date"]:
            raise ImportErrorDetail(
                f"Record {count}: shipping date precedes order date."
            )
        details = tuple(values[field] for field in ORDER_FIELDS)
        previous = order_details.setdefault(values["order_id"], details)
        if previous != details:
            raise ImportErrorDetail(
                f"Record {count}: inconsistent details for a shared order ID."
            )
        yield tuple(values[field] for field in PROCESSED_COLUMNS)
    if not count:
        raise ImportErrorDetail("Dataset contains no order lines.")


def create_dataset(
    identity: Path, name: str, payload: bytes, encoding: str
) -> DatasetEntry:
    if encoding not in {"utf-8-sig", "cp1252"}:
        raise ImportErrorDetail("Select UTF-8 or Windows-1252 encoding.")
    return publish_dataset(identity, name, parse_csv(payload, encoding))


def publish_dataset(
    identity: Path, name: str, records: Iterable[tuple[str | float | int, ...]]
) -> DatasetEntry:
    """Atomically publish fully validated canonical records."""
    root = library_root(identity)
    if not name.strip() or len(name) > 80 or not name.isprintable():
        raise ImportErrorDetail("Dataset name must be 1–80 printable characters.")
    # The supported local deployment runs one application worker.
    with LOCK:
        root.mkdir(mode=0o700, exist_ok=True)
        if len(dataset_files(root)) >= MAX_DATASETS:
            raise ImportErrorDetail(
                f"The local library limit is {MAX_DATASETS} imported datasets."
            )
        identifier = str(uuid.uuid4())
        temporary = root / f".{identifier}.pending"
        final = root / f"{identifier}.sqlite3"
        try:
            fd = os.open(temporary, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
            os.close(fd)
            fields = []
            for column in PROCESSED_COLUMNS:
                kind = (
                    "INTEGER"
                    if column in INTEGER_FIELDS
                    else "REAL"
                    if column in REAL_FIELDS
                    else "TEXT"
                )
                constraint = (
                    "PRIMARY KEY NOT NULL" if column == "row_id" else "NOT NULL"
                )
                fields.append(f'"{column}" {kind} {constraint}')
            with closing(sqlite3.connect(temporary)) as connection, connection:
                connection.execute(
                    "CREATE TABLE order_items (" + ", ".join(fields) + ")"
                )
                placeholders = ", ".join("?" for _ in PROCESSED_COLUMNS)
                connection.executemany(
                    f"INSERT INTO order_items VALUES ({placeholders})",
                    records,
                )
                for index, columns in INDEXES.items():
                    connection.execute(
                        f"CREATE INDEX idx_order_items_{index} "
                        f"ON order_items ({', '.join(columns)})"
                    )
                result = inspect_dataset(connection)
                if (
                    result.null_rows
                    or result.duplicate_row_ids
                    or result.invalid_ship_dates
                    or result.invalid_quantity
                    or result.invalid_discount
                ):
                    raise ImportErrorDetail("Database quality verification failed.")
                connection.execute(
                    "CREATE TABLE dataset_metadata (name TEXT NOT NULL, "
                    "rows INTEGER NOT NULL, first_date TEXT NOT NULL, "
                    "last_date TEXT NOT NULL)"
                )
                connection.execute(
                    "INSERT INTO dataset_metadata VALUES (?, ?, ?, ?)",
                    (name.strip(), result.rows, result.first_date, result.last_date),
                )
                if connection.execute("PRAGMA quick_check").fetchone()[0] != "ok":
                    raise OSError("Database integrity check failed.")
            os.replace(temporary, final)
            return DatasetEntry(
                id=identifier,
                name=name.strip(),
                rows=result.rows,
                first_date=result.first_date,
                last_date=result.last_date,
                original=False,
            )
        finally:
            temporary.unlink(missing_ok=True)


@router.get("", response_model=list[DatasetEntry])
def list_datasets(request: Request, store: Store):
    require_workspace_user(request, store)
    try:
        return catalog(store.path)
    except (OSError, sqlite3.Error, ValueError) as exc:
        raise HTTPException(503, "Dataset library is unavailable.") from exc


@router.get("/{dataset_id}", response_model=DatasetInfo)
def preview_dataset(dataset_id: str, request: Request, store: Store):
    require_workspace_user(request, store)
    try:
        with closing(
            read_database(safe_path(library_root(store.path), dataset_id))
        ) as connection:
            return inspect_dataset(connection)
    except (OSError, sqlite3.Error, ValueError) as exc:
        raise HTTPException(503, "Dataset preview is unavailable.") from exc


@router.post("", status_code=201, response_model=DatasetEntry)
async def import_dataset(request: Request, store: Store):
    _admin(request, store, mutate=True)
    if (
        request.headers.get("content-type", "").split(";")[0].strip().lower()
        != "text/csv"
    ):
        raise HTTPException(415, "Upload a CSV file with content type text/csv.")
    raw_name = request.headers.get("x-dataset-name", "")
    if len(raw_name) > 1000:
        raise HTTPException(422, "Dataset name is too long.")
    try:
        name = unquote(raw_name, errors="strict")
    except UnicodeError as exc:
        raise HTTPException(422, "Invalid dataset name.") from exc
    encoding = request.headers.get("x-dataset-encoding", "utf-8-sig")
    if not name.strip() or len(name) > 80 or not name.isprintable():
        raise HTTPException(422, "Dataset name must be 1–80 printable characters.")
    if encoding not in {"utf-8-sig", "cp1252"}:
        raise HTTPException(422, "Select UTF-8 or Windows-1252 encoding.")
    # Only one upload may buffer and validate data at a time in the supported
    # single-worker local deployment. Do not queue large bodies in memory.
    if not UPLOAD_LOCK.acquire(blocking=False):
        raise HTTPException(429, "Another import is in progress. Retry shortly.")
    try:
        body = bytearray()
        async for chunk in request.stream():
            if len(body) + len(chunk) > MAX_BYTES:
                raise HTTPException(413, "CSV exceeds the 16 MiB upload limit.")
            body.extend(chunk)
        # Recheck authority after streaming, before starting the import.
        _admin(request, store, mutate=True)
        return await run_in_threadpool(
            create_dataset, store.path, name, bytes(body), encoding
        )
    except ImportErrorDetail as exc:
        raise HTTPException(422, str(exc)) from exc
    except (OSError, sqlite3.Error) as exc:
        raise HTTPException(503, "Dataset import storage is unavailable.") from exc
    finally:
        UPLOAD_LOCK.release()
