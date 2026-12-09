"""Validate business documentation and SQL training examples."""

import json
import logging
import sys
from pathlib import Path
from typing import Any

import sqlglot
from sqlglot import exp

from config.settings import TRAINING_DIR
from src.database_manager import readonly_connection

DOCUMENTATION_FILE = TRAINING_DIR / "business_documentation.json"
QUERIES_FILE = TRAINING_DIR / "training_queries.json"

logger = logging.getLogger(__name__)


class TrainingValidationError(Exception):
    """Raised when training knowledge fails validation."""


def load_json(file_path: Path) -> Any:
    """Load a UTF-8 JSON training file."""
    if not file_path.is_file():
        raise TrainingValidationError(f"Training file not found: {file_path}")

    try:
        return json.loads(file_path.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        raise TrainingValidationError(f"Invalid training file: {file_path}") from exc


def validate_documentation() -> list[str]:
    """Validate business documentation entries."""
    documents = load_json(DOCUMENTATION_FILE)

    if not isinstance(documents, list) or not documents:
        raise TrainingValidationError("Business documentation must be a nonempty list.")

    if not all(
        isinstance(document, str) and document.strip() for document in documents
    ):
        raise TrainingValidationError("Invalid business documentation entry.")

    normalized = [document.strip().casefold() for document in documents]

    if len(normalized) != len(set(normalized)):
        raise TrainingValidationError("Duplicate business documentation entries.")

    return documents


def validate_training_queries() -> list[dict[str, str]]:
    """Validate and execute trusted training SQL examples."""
    queries = load_json(QUERIES_FILE)

    if not isinstance(queries, list) or len(queries) < 20:
        raise TrainingValidationError("At least 20 training queries are required.")

    seen_questions: set[str] = set()
    seen_sql: set[str] = set()

    with readonly_connection() as connection:
        for index, item in enumerate(queries, start=1):
            if not isinstance(item, dict):
                raise TrainingValidationError(f"Invalid training entry {index}.")

            if set(item) != {"question", "sql"}:
                raise TrainingValidationError(
                    f"Invalid training fields at entry {index}."
                )

            question = item["question"]
            sql = item["sql"]

            if not isinstance(question, str) or not question.strip():
                raise TrainingValidationError(f"Empty question at entry {index}.")

            if not isinstance(sql, str) or not sql.strip():
                raise TrainingValidationError(f"Empty SQL at entry {index}.")

            normalized_question = question.strip().casefold()

            if normalized_question in seen_questions:
                raise TrainingValidationError(f"Duplicate question at entry {index}.")

            seen_questions.add(normalized_question)

            statements = sqlglot.parse(
                sql,
                read="sqlite",
            )

            if len(statements) != 1 or not isinstance(statements[0], exp.Select):
                raise TrainingValidationError(
                    f"Expected one SELECT query at entry {index}."
                )

            statement = statements[0]

            normalized_sql = statement.sql(
                dialect="sqlite",
                normalize=True,
            )

            if normalized_sql in seen_sql:
                raise TrainingValidationError(f"Duplicate SQL at entry {index}.")

            seen_sql.add(normalized_sql)

            tables = {table.name.casefold() for table in statement.find_all(exp.Table)}

            if tables != {"order_items"}:
                raise TrainingValidationError(
                    f"Unexpected table references at entry {index}."
                )

            cursor = connection.execute(sql)
            rows = cursor.fetchall()

            print(f"[PASS] Q{index:02d} | {len(rows):,} result rows | {question}")

    return queries


def main() -> int:
    """Run training knowledge validation."""
    logging.basicConfig(
        level=logging.INFO,
        format="%(levelname)s | %(message)s",
    )

    print("=" * 76)
    print("VANNA AI TRAINING KNOWLEDGE VALIDATION")
    print("=" * 76)

    try:
        documents = validate_documentation()

        print(f"\nBusiness documentation entries: {len(documents)}")
        print("\nTRAINING QUERY VERIFICATION")
        print("-" * 76)

        queries = validate_training_queries()

        print("\nVALIDATION SUMMARY")
        print("-" * 76)

        print(f"Documentation entries: {len(documents)}")
        print(f"Training queries:      {len(queries)}")
        print(f"Executable queries:    {len(queries)}")
        print("Duplicate questions:   0")
        print("Duplicate SQL:         0")

        print("=" * 76)
        print("TRAINING KNOWLEDGE VALIDATION: PASS")
        print("=" * 76)

        return 0

    except Exception:
        logger.exception("Training knowledge validation failed.")
        return 1


if __name__ == "__main__":
    sys.exit(main())
