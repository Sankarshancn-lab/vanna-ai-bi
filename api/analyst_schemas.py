"""Request and response schemas for the AI Analyst."""

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, StrictFloat, StrictInt, StrictStr

from api.dataset_scope import DATASET_PATTERN

from src.query_service import MAX_QUESTION_LENGTH
from src.sql_security import MAX_RESULT_ROWS

ResultValue = StrictInt | StrictFloat | StrictStr | None


class QueryRequest(BaseModel):
    """Validate a natural-language business query."""

    model_config = ConfigDict(extra="forbid")
    dataset_id: str = Field(default="superstore", pattern=DATASET_PATTERN, strict=True)

    question: str = Field(
        min_length=1,
        max_length=MAX_QUESTION_LENGTH,
        strict=True,
    )

    max_rows: int = Field(
        default=MAX_RESULT_ROWS,
        ge=1,
        le=MAX_RESULT_ROWS,
        strict=True,
    )


class QueryData(BaseModel):
    """Represent structured database results."""

    columns: list[str]
    rows: list[list[ResultValue]]
    row_count: int
    truncated: bool


class QueryTimings(BaseModel):
    """Represent measured query performance."""

    generation_seconds: float
    execution_seconds: float
    total_seconds: float


class QueryResponse(BaseModel):
    """Successful AI Analyst response."""

    status: Literal["success"] = "success"
    dataset_id: str = "superstore"
    question: str
    sql: str
    result: QueryData
    timings: QueryTimings
