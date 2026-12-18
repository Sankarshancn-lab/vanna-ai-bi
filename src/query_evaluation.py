"""Evaluate result equivalence without feeding reference SQL to the model."""

from __future__ import annotations

import json
import math
from dataclasses import dataclass
from pathlib import Path

import sqlglot

from config.settings import EVALUATION_DIR
from src.sql_security import QueryResult, SQLiteValue, validate_sql

EVALUATION_FILE = EVALUATION_DIR / "unseen_queries.json"


@dataclass(frozen=True)
class EvaluationCase:
    """One held-out business question and its independent reference SQL."""

    id: str
    question: str
    reference_sql: str
    ordered: bool


def _canonical_sql(sql: str) -> str:
    return sqlglot.parse_one(sql, read="sqlite").sql(dialect="sqlite", normalize=True)


def load_cases(
    training_examples: tuple[tuple[str, str], ...],
    path: Path = EVALUATION_FILE,
) -> tuple[EvaluationCase, ...]:
    """Load exactly ten validated cases and reject exact training overlap."""
    raw = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(raw, list) or len(raw) != 10:
        raise ValueError("Evaluation requires exactly ten cases.")
    training_questions = {
        question.strip().casefold() for question, _ in training_examples
    }
    training_sql = {_canonical_sql(sql) for _, sql in training_examples}
    seen_questions: set[str] = set()
    seen_sql: set[str] = set()
    seen_ids: set[str] = set()
    cases = []
    for item in raw:
        if not isinstance(item, dict) or set(item) != {
            "id",
            "question",
            "reference_sql",
            "ordered",
        }:
            raise ValueError("Invalid evaluation case fields.")
        if not all(
            isinstance(item[key], str) and item[key].strip()
            for key in ("id", "question", "reference_sql")
        ):
            raise ValueError("Evaluation ID, question, and SQL must be nonempty.")
        if not isinstance(item["ordered"], bool):
            raise ValueError("Evaluation ordering policy must be a boolean.")
        case = EvaluationCase(**item)
        question = case.question.strip().casefold()
        canonical = _canonical_sql(validate_sql(case.reference_sql))
        if (
            question in training_questions
            or canonical in training_sql
            or question in seen_questions
            or canonical in seen_sql
            or case.id in seen_ids
        ):
            raise ValueError(f"Duplicate or training overlap in {case.id}.")
        seen_questions.add(question)
        seen_sql.add(canonical)
        seen_ids.add(case.id)
        cases.append(case)
    return tuple(cases)


def _cell_matches(actual: SQLiteValue, expected: SQLiteValue) -> bool:
    """Compare numbers by a strict tolerance and text/null values exactly."""
    if isinstance(expected, int):
        return isinstance(actual, (int, float)) and actual == expected
    if isinstance(expected, float):
        return (
            isinstance(actual, (int, float))
            and math.isfinite(actual)
            and math.isfinite(expected)
            and math.isclose(actual, expected, rel_tol=1e-9, abs_tol=1e-6)
        )
    return type(actual) is type(expected) and actual == expected


def _row_matches(
    actual: tuple[SQLiteValue, ...], expected: tuple[SQLiteValue, ...]
) -> bool:
    return len(actual) == len(expected) and all(
        _cell_matches(left, right) for left, right in zip(actual, expected, strict=True)
    )


def results_match(actual: QueryResult, expected: QueryResult, *, ordered: bool) -> bool:
    """Compare full result shapes and values, ignoring aliases but not columns."""
    if (
        actual.truncated
        or expected.truncated
        or len(actual.columns) != len(expected.columns)
        or len(actual.rows) != len(expected.rows)
    ):
        return False
    if ordered:
        return all(
            _row_matches(left, right)
            for left, right in zip(actual.rows, expected.rows, strict=True)
        )
    # Use a distinct matching row for each expected row to preserve multiplicity.
    # The benchmark's unordered cases group by distinct textual dimension keys.
    remaining = list(actual.rows)
    for row in expected.rows:
        for index, candidate in enumerate(remaining):
            if _row_matches(candidate, row):
                remaining.pop(index)
                break
        else:
            return False
    return not remaining


def preview_rows(result: QueryResult, limit: int = 20) -> list[list[SQLiteValue]]:
    """Return JSON-safe previews while keeping comparisons on the full rows."""

    def safe_value(value: SQLiteValue) -> SQLiteValue:
        if isinstance(value, bytes):
            return f"<binary: {len(value)} bytes>"
        if isinstance(value, float) and not math.isfinite(value):
            return "<non-finite>"
        return value

    return [[safe_value(value) for value in row] for row in result.rows[:limit]]
