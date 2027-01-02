"""Construct the local Vanna engine and maintain its knowledge corpus."""

from __future__ import annotations

import hashlib
import json
import logging
import os
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, Any

from config.settings import PROJECT_ROOT

if TYPE_CHECKING:
    from vanna.base import VannaBase

logger = logging.getLogger(__name__)
MODEL = "qwen2.5-coder:3b"
OLLAMA_HOST = os.environ.get("METRICLOOM_OLLAMA_HOST", "http://127.0.0.1:11434")
VECTOR_ROOT = PROJECT_ROOT / "chroma_db"

# The stored corpus remains fingerprint-compatible; retrieved documentation is
# neutralized at runtime for every canonical retail dataset.
DIMENSION_DOCUMENTS = {
    "region": "The region column stores the recorded geographic region.",
    "segment": "The segment column stores the recorded customer segment.",
    "category": "The category column stores the recorded product category.",
    "ship_mode": "The ship_mode column stores the recorded shipping mode.",
}


def neutralize_documentation(documents: list[str]) -> list[str]:
    """Remove fixed dimension-value claims without retraining Chroma."""
    return [next((replacement for field, replacement in DIMENSION_DOCUMENTS.items()
                  if doc.startswith(f"The {field} column contains ")), doc)
            for doc in documents]


@dataclass(frozen=True)
class KnowledgeCorpus:
    """Validated, immutable schema, documentation and question/SQL examples."""

    ddl: str
    documentation: tuple[str, ...]
    examples: tuple[tuple[str, str], ...]

    @property
    def fingerprint(self) -> str:
        """Identify this corpus to isolate changed training content."""
        payload = json.dumps(
            [self.ddl, sorted(self.documentation), sorted(self.examples)],
            ensure_ascii=False,
        )
        return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def create_engine(store_path: Path) -> VannaBase:
    """Create a persistent local Vanna 0.7.9 engine without SQL execution."""
    from vanna.chromadb import ChromaDB_VectorStore
    from vanna.ollama import Ollama

    class LocalVanna(ChromaDB_VectorStore, Ollama):
        """Combine the documented ChromaDB and Ollama integrations."""

        def __init__(self, config: dict[str, Any]) -> None:
            ChromaDB_VectorStore.__init__(self, config=config)
            Ollama.__init__(self, config=config)
            self.dialect = "SQLite"

        def get_related_documentation(self, question: str, **kwargs: Any) -> list[str]:
            return neutralize_documentation(
                super().get_related_documentation(question, **kwargs)
            )

    store_path.mkdir(parents=True, exist_ok=True)
    return LocalVanna(
        {
            "path": str(store_path),
            "client": "persistent",
            "model": MODEL,
            "ollama_host": OLLAMA_HOST,
            "ollama_timeout": 240.0,
            "keep_alive": "15m",
            "options": {"temperature": 0, "num_ctx": 4096, "num_predict": 256},
            "n_results_sql": 3,
            "n_results_documentation": 5,
            "n_results_ddl": 1,
            "initial_prompt": (
                "You are a SQLite business intelligence expert. Use the provided "
                "schema and business definitions. Return one read-only SELECT "
                "query, with no explanations or intermediate SQL. Do not invent "
                "tables or columns. Do not assume dimension values or dates from "
                "another dataset. Dataset date bounds are metadata, not requested "
                "filters: apply only filters the question asks for. "
                "Respect the requested analysis grain. For average shipping duration "
                "per order (including 'each distinct order once'), first select "
                "DISTINCT order_id, order_date, ship_date FROM order_items in a "
                "subquery, applying any requested filters there; then calculate "
                "AVG(JULIANDAY(ship_date) - JULIANDAY(order_date)) over that "
                "deduplicated subquery. Never average raw order_items for an "
                "order-level average shipping duration."
            ),
        }
    )


def _stored_documents(collection: Any) -> list[str]:
    """Read saved documents without retrieving their embedding vectors."""
    documents = collection.get(include=["documents"])["documents"]
    if documents is None or not all(isinstance(item, str) for item in documents):
        raise RuntimeError("Missing or invalid vector-store documents.")
    return documents


def _stored_examples(collection: Any) -> set[tuple[str, str]]:
    """Decode the question/SQL JSON documents used by Vanna Chroma storage."""
    examples = []
    for document in _stored_documents(collection):
        item = json.loads(document)
        examples.append((item["question"], item["sql"]))
    if len(examples) != len(set(examples)):
        raise RuntimeError("Duplicate stored SQL examples.")
    return set(examples)


def train_knowledge(engine: Any, corpus: KnowledgeCorpus) -> dict[str, int]:
    """Insert missing corpus entries and verify their persisted contents."""
    expected_ddl = {corpus.ddl}
    expected_docs = set(corpus.documentation)
    expected_examples = set(corpus.examples)
    old_ddl = _stored_documents(engine.ddl_collection)
    old_docs = _stored_documents(engine.documentation_collection)
    old_examples = _stored_examples(engine.sql_collection)
    if (
        len(old_ddl) != len(set(old_ddl))
        or len(old_docs) != len(set(old_docs))
        or not set(old_ddl) <= expected_ddl
        or not set(old_docs) <= expected_docs
        or not old_examples <= expected_examples
    ):
        raise RuntimeError("Unexpected or duplicate knowledge in this store.")

    if corpus.ddl not in old_ddl:
        engine.train(ddl=corpus.ddl)
    for document in corpus.documentation:
        if document not in old_docs:
            engine.train(documentation=document)
    for question, sql in corpus.examples:
        if (question, sql) not in old_examples:
            engine.train(question=question, sql=sql)

    ddl = _stored_documents(engine.ddl_collection)
    docs = _stored_documents(engine.documentation_collection)
    examples = _stored_examples(engine.sql_collection)
    if (
        set(ddl) != expected_ddl
        or len(ddl) != len(expected_ddl)
        or set(docs) != expected_docs
        or len(docs) != len(expected_docs)
        or examples != expected_examples
    ):
        raise RuntimeError("Persisted training knowledge does not match the corpus.")
    counts = {"ddl": len(ddl), "documentation": len(docs), "sql": len(examples)}
    logger.info("Training corpus verified: %s", counts)
    return counts
