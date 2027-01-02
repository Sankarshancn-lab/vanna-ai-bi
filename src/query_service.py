"""Expose one secure, reusable natural language business query operation."""

from __future__ import annotations

import logging
from dataclasses import dataclass
from pathlib import Path
from time import perf_counter
from typing import Literal, Protocol

from config.settings import DATABASE_FILE
from src.sql_security import (
    MAX_RESULT_ROWS,
    QueryResult,
    SQLExecutionError,
    SQLSecurityError,
    execute_readonly,
)
from src.vanna_engine import VECTOR_ROOT, KnowledgeCorpus, create_engine

logger = logging.getLogger(__name__)
MAX_QUESTION_LENGTH = 500
FailureStage = Literal["input", "setup", "generation", "validation", "execution"]


class SQLGenerator(Protocol):
    """Minimal Vanna-compatible interface for local SQL generation."""

    def generate_sql(self, *, question: str, allow_llm_to_see_data: bool) -> object:
        """Generate candidate SQL for the supplied question."""
        ...


class QueryServiceError(RuntimeError):
    """Provide an actionable stage and a safe user-facing error message."""

    def __init__(self, stage: FailureStage, message: str) -> None:
        super().__init__(message)
        self.stage = stage


@dataclass(frozen=True)
class BusinessQueryResult:
    """A successful, bounded business query and its observed timings."""

    question: str
    sql: str
    result: QueryResult
    generation_seconds: float
    total_seconds: float


def validate_question(question: str) -> str:
    """Reject invalid or excessively long text before requesting the model."""
    if not isinstance(question, str):
        raise QueryServiceError("input", "Enter a question as text.")
    if not question.strip():
        raise QueryServiceError("input", "Enter a nonempty business question.")
    if len(question) > MAX_QUESTION_LENGTH:
        raise QueryServiceError(
            "input", f"Questions must be at most {MAX_QUESTION_LENGTH} characters."
        )
    if any(not char.isprintable() and char not in "\n\r\t" for char in question):
        raise QueryServiceError("input", "Question contains invalid characters.")
    return question.strip()


class QueryService:
    """Coordinate AI generation and the existing read-only SQL executor."""

    def __init__(
        self,
        engine: SQLGenerator,
        database_path: Path = DATABASE_FILE,
        *,
        dataset_context: str = "",
    ) -> None:
        self._engine = engine
        self._database_path = Path(database_path)
        self._dataset_context = dataset_context

    def for_dataset(self, database_path: Path, context: str) -> QueryService:
        """Bind an independent service to a server-resolved database."""
        return QueryService(self._engine, database_path, dataset_context=context)

    def ask(
        self, question: str, *, max_rows: int = MAX_RESULT_ROWS
    ) -> BusinessQueryResult:
        """Generate, validate and run SQL without exposing database rows to the LLM."""
        cleaned_question = validate_question(question)
        if type(max_rows) is not int or not 1 <= max_rows <= MAX_RESULT_ROWS:
            raise QueryServiceError(
                "input", f"Result limit must be between 1 and {MAX_RESULT_ROWS}."
            )

        started = perf_counter()
        try:
            candidate = self._engine.generate_sql(
                question=(f"{cleaned_question}\n\n{self._dataset_context}"
                          if self._dataset_context else cleaned_question),
                allow_llm_to_see_data=False
            )
        except Exception as exc:
            logger.warning("Local SQL generation failed: %s", type(exc).__name__)
            raise QueryServiceError(
                "generation", "SQL generation failed. Check the local Ollama service."
            ) from exc
        generation_seconds = perf_counter() - started

        if not isinstance(candidate, str) or not candidate.strip():
            raise QueryServiceError(
                "generation", "The model did not return SQL. Rephrase the question."
            )
        if "intermediate_sql" in candidate.casefold():
            raise QueryServiceError(
                "validation", "Intermediate queries are not permitted."
            )

        sql = candidate.strip()
        try:
            # execute_readonly validates the original SQL and enforces SQLite
            # authorizer, read-only mode, row cap and query timeout.
            result = execute_readonly(
                sql, database_path=self._database_path, max_rows=max_rows
            )
        except SQLSecurityError as exc:
            raise QueryServiceError(
                "validation",
                "Generated SQL was rejected by the read-only policy. "
                "Rephrase the question.",
            ) from exc
        except SQLExecutionError as exc:
            raise QueryServiceError(
                "execution", "Unable to complete the SQL query safely."
            ) from exc

        return BusinessQueryResult(
            question=cleaned_question,
            sql=sql,
            result=result,
            generation_seconds=generation_seconds,
            total_seconds=perf_counter() - started,
        )


def open_query_service(corpus: KnowledgeCorpus) -> QueryService:
    """Open the existing fingerprinted vector store; do not retrain it."""
    path = VECTOR_ROOT / corpus.fingerprint
    if not DATABASE_FILE.is_file():
        raise QueryServiceError("setup", "Build the SQLite database first.")
    if not path.is_dir():
        raise QueryServiceError("setup", "Train the Vanna knowledge store first.")

    try:
        engine = create_engine(path)
    except Exception as exc:
        logger.warning("Query service setup failed: %s", type(exc).__name__)
        raise QueryServiceError(
            "setup", "Unable to initialize the local Vanna engine."
        ) from exc
    return QueryService(engine, database_path=DATABASE_FILE)
