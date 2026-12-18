"""Verify one AI-generated query against an independent reference query."""

import logging
import math
from time import perf_counter

from scripts.train_vanna import load_corpus
from src.sql_security import QueryResult, execute_readonly
from src.vanna_engine import VECTOR_ROOT, create_engine

logger = logging.getLogger(__name__)
QUESTION = "What was the total profit in the Technology category in 2017?"
REFERENCE_SQL = (
    "SELECT SUM(profit) FROM order_items "
    "WHERE category = 'Technology' "
    "AND order_date >= '2017-01-01' AND order_date < '2018-01-01'"
)


def scalar(result: QueryResult) -> float:
    """Require one complete, finite numeric result."""
    if result.truncated or len(result.rows) != 1 or len(result.rows[0]) != 1:
        raise ValueError("Expected exactly one numeric value.")
    value = result.rows[0][0]
    if not isinstance(value, (int, float)) or not math.isfinite(value):
        raise ValueError("Expected a finite numeric value.")
    return float(value)


def main() -> int:
    """Run generation, SQL validation, read-only execution and comparison."""
    logging.basicConfig(level=logging.INFO, format="%(levelname)s | %(message)s")
    try:
        corpus = load_corpus()
        path = VECTOR_ROOT / corpus.fingerprint
        if not path.is_dir():
            raise RuntimeError("Run scripts.train_vanna before this demonstration.")
        engine = create_engine(path)
        started = perf_counter()
        generated_sql = engine.generate_sql(
            question=QUESTION, allow_llm_to_see_data=False
        )
        generation_seconds = perf_counter() - started
        generated = execute_readonly(generated_sql)
        reference = execute_readonly(REFERENCE_SQL)
        actual = scalar(generated)
        expected = scalar(reference)
        match = math.isclose(actual, expected, rel_tol=1e-9, abs_tol=1e-6)
        print("\nSECURE NATURAL LANGUAGE-TO-SQL VERIFICATION")
        print(f"Question:           {QUESTION}")
        print(f"Generated SQL:      {generated_sql}")
        print(f"Reference SQL:      {REFERENCE_SQL}")
        print(f"AI query result:    {actual:,.4f}")
        print(f"Reference result:   {expected:,.4f}")
        print(f"Generation time:   {generation_seconds:.3f} seconds")
        print(f"SQL execution time: {generated.elapsed_seconds:.6f} seconds")
        print(f"Result comparison:  {'PASS' if match else 'FAIL'}")
        print(f"SECURE SQL SMOKE TEST: {'PASS' if match else 'FAIL'}")
        return 0 if match else 1
    except Exception:
        logger.exception("Secure SQL verification failed.")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
