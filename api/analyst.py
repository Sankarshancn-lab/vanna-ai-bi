"""Expose the existing secure Vanna AI query service."""

import logging
import math
from datetime import date
from functools import lru_cache
from threading import Lock

from fastapi import APIRouter, HTTPException, Request

from api.analyst_schemas import (
    QueryData,
    QueryRequest,
    QueryResponse,
    QueryTimings,
    ResultValue,
)
from api.auth.routes import Store
from api.dataset_library import ORIGINAL_ID, library_root, read_entry, safe_path
from scripts.train_vanna import load_corpus
from src.query_service import (
    QueryService,
    QueryServiceError,
    open_query_service,
)

logger = logging.getLogger(__name__)

router = APIRouter(
    prefix="/api/v1/analyst",
    tags=["AI Analyst"],
)

QUERY_LOCK = Lock()
MAX_RESPONSE_BYTES = 1_000_000


@lru_cache(maxsize=1)
def get_query_service() -> QueryService:
    """Initialize and reuse the existing trained query service."""

    return open_query_service(load_corpus())


def serialize_value(value: object) -> ResultValue:
    """Return a safe JSON-compatible database value."""

    if value is None:
        return None

    if type(value) is int or isinstance(value, str):
        return value

    if isinstance(value, float) and math.isfinite(value):
        return value

    raise HTTPException(
        status_code=422,
        detail={
            "code": "unsupported_result",
            "message": "The query returned an unsupported value.",
        },
    )


@router.post("/query", response_model=QueryResponse)
def ask_business(request: QueryRequest, http_request: Request, store: Store) -> QueryResponse:
    """Generate and execute a secure business query."""

    if "dataset_id" in http_request.query_params:
        raise HTTPException(422, "Specify dataset_id only in the request body.")

    # Resolve the immutable dataset before contacting the model.
    path = None
    context = ""
    if request.dataset_id != ORIGINAL_ID:
        path = safe_path(library_root(store.path), request.dataset_id)
        try:
            entry = read_entry(path)
            first = date.fromisoformat(entry.first_date or "")
            last = date.fromisoformat(entry.last_date or "")
            if first > last:
                raise ValueError("Invalid dataset date range.")
        except (OSError, ValueError) as exc:
            raise HTTPException(503, "Dataset metadata unavailable.") from exc
        context = (f"Selected dataset ID: {request.dataset_id}. "
                   f"Recorded order dates: {first.isoformat()} through {last.isoformat()}. "
                   "Use only order_items in the selected database. Do not assume "
                   "dimension values or dates from another dataset. Do not change "
                   "the requested filters to fit the recorded dates.")

    if not QUERY_LOCK.acquire(blocking=False):
        raise HTTPException(
            status_code=429,
            detail={
                "code": "analyst_busy",
                "message": "The AI Analyst is busy. Please retry shortly.",
            },
        )

    try:
        try:
            service = get_query_service()
            if path is not None:
                service = service.for_dataset(path, context)

        except Exception as exc:
            logger.warning(
                "Analyst initialization failed: %s",
                type(exc).__name__,
            )

            raise HTTPException(
                status_code=503,
                detail={
                    "code": "analyst_unavailable",
                    "message": "The AI Analyst is currently unavailable.",
                },
            ) from exc

        try:
            response = service.ask(
                request.question,
                max_rows=request.max_rows,
            )

        except QueryServiceError as exc:
            code = 503 if exc.stage in {"setup", "generation"} else 422

            raise HTTPException(
                status_code=code,
                detail={
                    "code": exc.stage,
                    "message": str(exc),
                },
            ) from exc

        result = response.result

        rows = [
            [serialize_value(value) for value in row]
            for row in result.rows
        ]

        output = QueryResponse(
            dataset_id=request.dataset_id,
            question=response.question,
            sql=response.sql,
            result=QueryData(
                columns=list(result.columns),
                rows=rows,
                row_count=len(rows),
                truncated=result.truncated,
            ),
            timings=QueryTimings(
                generation_seconds=response.generation_seconds,
                execution_seconds=result.elapsed_seconds,
                total_seconds=response.total_seconds,
            ),
        )

        if len(output.model_dump_json().encode("utf-8")) > MAX_RESPONSE_BYTES:
            raise HTTPException(
                status_code=422,
                detail={
                    "code": "response_too_large",
                    "message": "Request fewer rows or narrower results.",
                },
            )

        return output

    finally:
        QUERY_LOCK.release()
