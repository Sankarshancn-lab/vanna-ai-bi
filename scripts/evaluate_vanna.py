"""Run held-out text-to-SQL evaluation and save a reproducible JSON report."""

from __future__ import annotations

import io
import json
import logging
from contextlib import redirect_stdout
from datetime import UTC, datetime
from importlib.metadata import version
from statistics import mean
from time import perf_counter
from typing import Any

from config.settings import REPORTS_DIR
from scripts.train_vanna import load_corpus
from src.query_evaluation import load_cases, preview_rows, results_match
from src.sql_security import execute_readonly, validate_sql
from src.vanna_engine import MODEL, VECTOR_ROOT, create_engine

logger = logging.getLogger(__name__)
REPORT_PATH = REPORTS_DIR / "vanna_evaluation_report.json"


def main() -> int:
    """Benchmark ten unseen questions, counting failed cases in the denominator."""
    logging.basicConfig(level=logging.WARNING, format="%(levelname)s | %(message)s")
    try:
        corpus = load_corpus()
        cases = load_cases(corpus.examples)
        references = [execute_readonly(case.reference_sql) for case in cases]
        if any(result.truncated for result in references):
            raise ValueError("A reference query exceeded the evaluation row limit.")
        path = VECTOR_ROOT / corpus.fingerprint
        if not path.is_dir():
            raise RuntimeError("The trained Vanna knowledge store was not found.")
        engine = create_engine(path)
        records: list[dict[str, Any]] = []
        print("\nVANNA AI | HELD-OUT TEXT-TO-SQL EVALUATION")
        print("=" * 76)
        for case, reference in zip(cases, references, strict=True):
            record: dict[str, Any] = {
                "id": case.id,
                "question": case.question,
                "reference_sql": case.reference_sql,
                "ordered": case.ordered,
                "reference_rows": len(reference.rows),
                "reference_preview": preview_rows(reference),
                "generated_sql": None,
                "generation_seconds": None,
                "validation_passed": False,
                "execution_passed": False,
                "result_match": False,
                "failure_stage": None,
                "error": None,
            }
            stage = "generation"
            started = perf_counter()
            try:
                # Vanna 0.7.9 prints prompts and responses to stdout. The console
                # report retains the question and generated SQL, not raw prompts.
                with redirect_stdout(io.StringIO()):
                    generated = engine.generate_sql(
                        question=case.question, allow_llm_to_see_data=False
                    )
                record["generation_seconds"] = perf_counter() - started
                if not isinstance(generated, str) or not generated.strip():
                    raise ValueError("The model returned no SQL text.")
                record["generated_sql"] = generated
                stage = "validation"
                validate_sql(generated)
                record["validation_passed"] = True
                stage = "execution"
                actual = execute_readonly(generated)
                record["execution_passed"] = True
                record["sql_execution_seconds"] = actual.elapsed_seconds
                record["generated_rows"] = len(actual.rows)
                record["generated_preview"] = preview_rows(actual)
                record["truncated"] = actual.truncated
                stage = "result_comparison"
                record["result_match"] = results_match(
                    actual, reference, ordered=case.ordered
                )
                if not record["result_match"]:
                    record["failure_stage"] = stage
                    record["error"] = "Result mismatch or incomplete result."
            except Exception as exc:
                if record["generation_seconds"] is None:
                    record["generation_seconds"] = perf_counter() - started
                record["failure_stage"] = stage
                record["error"] = f"{type(exc).__name__}: {exc}"
            records.append(record)
            label = "PASS" if record["result_match"] else "FAIL"
            print(f"[{label}] {case.id} | {case.question}")
            print(f"       SQL: {record['generated_sql']}")
            print(f"       Generation: {record['generation_seconds']:.3f} s")
            if record["result_match"]:
                print(f"       Result preview: {record['generated_preview'][:3]}")
            else:
                print(f"       {record['failure_stage']}: {record['error']}")

        count = len(records)
        matched = sum(record["result_match"] for record in records)
        validated = sum(record["validation_passed"] for record in records)
        executed = sum(record["execution_passed"] for record in records)
        average_time = mean(record["generation_seconds"] for record in records)
        summary = {
            "questions": count,
            "validation_passed": validated,
            "execution_passed": executed,
            "result_matches": matched,
            "execution_accuracy_percent": 100.0 * matched / count,
            "mean_generation_attempt_seconds": average_time,
        }
        report = {
            "created_utc": datetime.now(UTC).isoformat(),
            "model": MODEL,
            "training_fingerprint": corpus.fingerprint,
            "versions": {p: version(p) for p in ("vanna", "chromadb", "sqlglot")},
            "comparison": "Exact text/counts; numeric tolerance; aliases ignored",
            "summary": summary,
            "cases": records,
        }
        REPORT_PATH.parent.mkdir(parents=True, exist_ok=True)
        temporary = REPORT_PATH.with_suffix(".tmp")
        temporary.write_text(
            json.dumps(report, indent=2, allow_nan=False), encoding="utf-8"
        )
        temporary.replace(REPORT_PATH)
        print("=" * 76)
        print(f"Questions evaluated: {count}")
        print(f"SQL policy passed:   {validated}/{count}")
        print(f"SQL executed:        {executed}/{count}")
        print(f"Correct results:     {matched}/{count}")
        print(f"Execution accuracy:  {100.0 * matched / count:.2f}%")
        print(f"Mean attempt time:   {average_time:.3f} seconds")
        print(f"Report: {REPORT_PATH}")
        print("EVALUATION COMPLETED (see accuracy above)")
        return 0
    except Exception:
        logger.exception("Evaluation could not be completed.")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
