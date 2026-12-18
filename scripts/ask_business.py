"""Demonstrate the application-facing service without a web interface."""

import argparse
import io
import logging
import sys
from contextlib import redirect_stdout

from scripts.train_vanna import load_corpus
from src.query_service import QueryServiceError, open_query_service, validate_question

logger = logging.getLogger(__name__)


def main() -> int:
    """Accept one business question and display the bounded query result."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("question", help="Natural language business question")
    arguments = parser.parse_args()
    logging.basicConfig(level=logging.WARNING, format="%(levelname)s | %(message)s")
    try:
        question = validate_question(arguments.question)
        # Vanna 0.7.9 prints its prompts. Suppress those only in this
        # single-threaded CLI, not in the reusable service.
        with redirect_stdout(io.StringIO()):
            service = open_query_service(load_corpus())
            response = service.ask(question)
    except QueryServiceError as exc:
        print(f"QUERY FAILED [{exc.stage}]: {exc}", file=sys.stderr)
        return 1
    except Exception as exc:
        logger.error("Unexpected query failure: %s", type(exc).__name__)
        print("QUERY FAILED: Check the database and knowledge store.", file=sys.stderr)
        return 1

    result = response.result
    print("=" * 72)
    print("SUPERSTORE INTELLIGENCE | BUSINESS QUERY")
    print("=" * 72)
    print(f"Question: {response.question}")
    print(f"Generated SQL: {response.sql}")
    print("\nRESULT")
    print(" | ".join(result.columns))
    for row in result.rows[:20]:
        print(" | ".join(repr(value) for value in row))
    if not result.rows:
        print("No matching rows.")
    if len(result.rows) > 20:
        print("Console preview: first 20 rows only.")
    print(f"Returned rows: {len(result.rows)}")
    if result.truncated:
        print("Warning: results were truncated by the safety limit.")
    print(f"Generation: {response.generation_seconds:.3f} s")
    print(f"SQL execution: {result.elapsed_seconds:.6f} s")
    print(f"Total query time: {response.total_seconds:.3f} s")
    print("BUSINESS QUERY: PASS")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
