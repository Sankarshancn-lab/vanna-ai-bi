"""Evaluate the existing Vanna model on Original and an isolated sample import.

This is an actual model benchmark, not a deterministic SQL unit test. Reference
SQL is executed independently and is never sent to Vanna. No identity database
or existing imported dataset is modified.
"""
from dataclasses import dataclass
from pathlib import Path
from tempfile import TemporaryDirectory

from api.dataset_library import create_dataset, library_root, safe_path
from config.settings import DATABASE_FILE, PROJECT_ROOT
from scripts.train_vanna import load_corpus
from src.query_evaluation import results_match
from src.query_service import QueryService, QueryServiceError, open_query_service
from src.sql_security import execute_readonly
from src.vanna_engine import MODEL


@dataclass(frozen=True)
class Case:
    question: str
    sql: str
    ordered: bool = False


def cases(first: str) -> tuple[Case, ...]:
    return (
        Case("How much revenue was recorded across all order lines?", "SELECT SUM(sales) FROM order_items"),
        Case("Calculate aggregate net profit for all recorded orders.", "SELECT SUM(profit) FROM order_items"),
        Case("What percentage of recorded revenue is total profit?", "SELECT 100.0 * SUM(profit) / NULLIF(SUM(sales), 0) FROM order_items"),
        Case("Count distinct order identifiers.", "SELECT COUNT(DISTINCT order_id) FROM order_items"),
        Case("Count distinct customer identifiers.", "SELECT COUNT(DISTINCT customer_id) FROM order_items"),
        Case("Calculate revenue divided by the number of distinct orders.", "SELECT SUM(sales) / NULLIF(COUNT(DISTINCT order_id), 0) FROM order_items"),
        Case("List each order month (YYYY-MM) and its revenue, oldest first.", "SELECT STRFTIME('%Y-%m', order_date), SUM(sales) FROM order_items GROUP BY 1 ORDER BY 1", True),
        Case("For every recorded region, list region and aggregate revenue.", "SELECT region, SUM(sales) FROM order_items GROUP BY region"),
        Case("For every recorded category, list category and aggregate profit.", "SELECT category, SUM(profit) FROM order_items GROUP BY category"),
        Case("Across all lines, how many units were sold?", "SELECT SUM(quantity) FROM order_items"),
        Case("Count individual order lines with strictly negative profit.", "SELECT COUNT(*) FROM order_items WHERE profit < 0"),
        Case("What is the unweighted average line-item discount as a percentage?", "SELECT AVG(discount)*100.0 FROM order_items"),
        Case("Calculate mean shipping duration in days, counting each distinct order once.", "SELECT AVG(JULIANDAY(ship_date)-JULIANDAY(order_date)) FROM (SELECT DISTINCT order_id, order_date, ship_date FROM order_items)"),
        Case("List up to five product IDs and total revenue, highest revenue first, then product ID ascending for ties.", "SELECT product_id, SUM(sales) FROM order_items GROUP BY product_id ORDER BY 2 DESC, product_id LIMIT 5", True),
        Case(f"Calculate total revenue for order date {first} only.", f"SELECT SUM(sales) FROM order_items WHERE order_date = '{first}'"),
    )


def evaluate(label: str, path: Path, service: QueryService) -> bool:
    first = execute_readonly("SELECT MIN(order_date) FROM order_items", database_path=path).rows[0][0]
    # Date literals originate only from the canonical, validated database.
    from datetime import date
    first_date = date.fromisoformat(str(first)).isoformat()
    generated = executed = accurate = rejected = 0
    generation_seconds = total_seconds = 0.0
    suite = cases(first_date)
    for index, case in enumerate(suite, 1):
        expected = execute_readonly(case.sql, database_path=path)
        try:
            output = service.ask(case.question)
        except QueryServiceError as exc:
            generated += int(exc.stage in {"validation", "execution"})
            rejected += int(exc.stage == "validation")
            print(f"[FAIL] {label} Q{index:02d} | {exc.stage}", flush=True)
            continue
        generated += 1
        executed += 1
        match = results_match(output.result, expected, ordered=case.ordered)
        accurate += int(match)
        generation_seconds += output.generation_seconds
        total_seconds += output.total_seconds
        print(f"[{'PASS' if match else 'FAIL'}] {label} Q{index:02d} | {output.total_seconds:.3f}s", flush=True)
    print(f"{label}: generated {generated}/{len(suite)}, executed {executed}/{len(suite)}, accurate {accurate}/{len(suite)}, policy rejected {rejected}")
    if executed:
        print(f"Mean successful generation {generation_seconds/executed:.3f}s; mean successful total {total_seconds/executed:.3f}s")
    return accurate == len(suite)


def main() -> int:
    print(f"Dataset-aware actual LLM evaluation: {MODEL}", flush=True)
    service = open_query_service(load_corpus())
    sample = PROJECT_ROOT / "docs" / "product" / "sample_retail_v2.csv"
    with TemporaryDirectory(prefix="metricloom-m4-") as temporary:
        identity = Path(temporary) / "isolated.sqlite3"
        entry = create_dataset(identity, "Benchmark sample", sample.read_bytes(), "utf-8-sig")
        path = safe_path(library_root(identity), entry.id)
        context = (f"Selected dataset ID: {entry.id}. Recorded order dates: {entry.first_date} through {entry.last_date}. "
                   "Use only order_items in the selected database. Do not assume values or dates from another dataset or change requested filters.")
        original_ok = evaluate("Original Superstore", DATABASE_FILE, service)
        sample_ok = evaluate("Imported sample", path, service.for_dataset(path, context))
    print("Model accuracy must not be inferred from deterministic tests. Resource usage was not measured by this harness.")
    return 0 if original_ok and sample_ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
