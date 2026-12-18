"""Test training reconciliation without a running LLM or embedding download."""

import json

import pytest

from src.vanna_engine import KnowledgeCorpus, train_knowledge


class FakeCollection:
    """In-memory stand-in for the Chroma collection document interface."""

    def __init__(self) -> None:
        self.documents: list[str] = []

    def get(self, *, include: list[str]) -> dict[str, list[str]]:
        assert include == ["documents"]
        return {"documents": self.documents.copy()}


class FakeEngine:
    """Simulate the Vanna train API for deterministic unit tests."""

    def __init__(self) -> None:
        self.ddl_collection = FakeCollection()
        self.documentation_collection = FakeCollection()
        self.sql_collection = FakeCollection()
        self.calls = 0

    def train(self, **kwargs: str) -> None:
        self.calls += 1
        if "ddl" in kwargs:
            self.ddl_collection.documents.append(kwargs["ddl"])
        elif "documentation" in kwargs:
            self.documentation_collection.documents.append(kwargs["documentation"])
        else:
            self.sql_collection.documents.append(json.dumps(kwargs))


@pytest.fixture
def corpus() -> KnowledgeCorpus:
    return KnowledgeCorpus(
        "CREATE TABLE sales (amount REAL)",
        ("Revenue is sales",),
        (("Total revenue?", "SELECT SUM(amount) FROM sales"),),
    )


def test_training_and_repeat(corpus: KnowledgeCorpus) -> None:
    engine = FakeEngine()
    assert train_knowledge(engine, corpus) == {"ddl": 1, "documentation": 1, "sql": 1}
    assert engine.calls == 3
    train_knowledge(engine, corpus)
    assert engine.calls == 3


def test_partial_training(corpus: KnowledgeCorpus) -> None:
    engine = FakeEngine()
    engine.ddl_collection.documents.append(corpus.ddl)
    train_knowledge(engine, corpus)
    assert engine.calls == 2


def test_reject_unexpected_data(corpus: KnowledgeCorpus) -> None:
    engine = FakeEngine()
    engine.documentation_collection.documents.append("Unrelated documentation")
    with pytest.raises(RuntimeError, match="Unexpected"):
        train_knowledge(engine, corpus)
    assert engine.calls == 0


def test_fingerprint_changes(corpus: KnowledgeCorpus) -> None:
    changed = KnowledgeCorpus(corpus.ddl, ("Changed",), corpus.examples)
    assert corpus.fingerprint != changed.fingerprint
    assert len(corpus.fingerprint) == 64
