"""Populate and verify the persistent local Vanna knowledge store."""

import logging
from time import perf_counter

from config.settings import ORDER_ITEMS_TABLE
from scripts.validate_training import validate_documentation, validate_training_queries
from src.database_manager import readonly_connection
from src.vanna_engine import (
    VECTOR_ROOT,
    KnowledgeCorpus,
    create_engine,
    train_knowledge,
)

logger = logging.getLogger(__name__)


def load_corpus() -> KnowledgeCorpus:
    """Reuse existing trusted training validation and read actual table DDL."""
    documents = validate_documentation()
    queries = validate_training_queries()
    with readonly_connection() as connection:
        row = connection.execute(
            "SELECT sql FROM sqlite_schema WHERE type = 'table' AND name = ?",
            (ORDER_ITEMS_TABLE,),
        ).fetchone()
    if row is None or not isinstance(row[0], str) or not row[0].strip():
        raise RuntimeError("Database table DDL was not found.")
    return KnowledgeCorpus(
        ddl=row[0],
        documentation=tuple(documents),
        examples=tuple((item["question"], item["sql"]) for item in queries),
    )


def main() -> int:
    """Validate the corpus, train ChromaDB, and verify knowledge retrieval."""
    logging.basicConfig(level=logging.INFO, format="%(levelname)s | %(message)s")
    started = perf_counter()
    try:
        corpus = load_corpus()
        path = VECTOR_ROOT / corpus.fingerprint
        engine = create_engine(path)
        counts = train_knowledge(engine, corpus)
        question = "How much revenue did the business generate?"
        ddl = engine.get_related_ddl(question)
        docs = engine.get_related_documentation(question)
        examples = engine.get_similar_question_sql(question)
        if not ddl or not docs or not examples:
            raise RuntimeError("Knowledge retrieval returned an empty category.")
        print("\nVANNA KNOWLEDGE VERIFICATION")
        print(f"DDL entries: {counts['ddl']}")
        print(f"Documentation entries: {counts['documentation']}")
        print(f"SQL examples: {counts['sql']}")
        print(f"Retrieved: {len(ddl)} DDL, {len(docs)} docs, {len(examples)} SQL")
        print(f"Store: {path}")
        print(f"Elapsed: {perf_counter() - started:.2f} seconds")
        print("VANNA KNOWLEDGE TRAINING: PASS")
        return 0
    except Exception:
        logger.exception("Vanna knowledge training failed.")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
