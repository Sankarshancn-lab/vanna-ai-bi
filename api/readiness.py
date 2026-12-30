"""Check application dependencies without rebuilding or retraining."""

import json
import logging
from urllib.request import urlopen

from api.schemas import DependencyChecks
from scripts.train_vanna import load_corpus
from src.sql_security import execute_readonly
from src.vanna_engine import MODEL, OLLAMA_HOST, VECTOR_ROOT

logger = logging.getLogger(__name__)


def check_database() -> bool:
    """Verify that the business database is readable."""

    try:
        result = execute_readonly(
            "SELECT row_id FROM order_items LIMIT 1",
            max_rows=1,
        )
        return bool(result.rows)

    except Exception as exc:
        logger.warning(
            "Database readiness check failed: %s",
            type(exc).__name__,
        )
        return False


def check_knowledge_store() -> bool:
    """Verify availability of the expected persistent knowledge store."""

    try:
        corpus = load_corpus()
        store = VECTOR_ROOT / corpus.fingerprint
        storage_file = store / "chroma.sqlite3"

        return (
            store.is_dir()
            and storage_file.is_file()
            and storage_file.stat().st_size > 0
        )

    except Exception as exc:
        logger.warning(
            "Knowledge store readiness check failed: %s",
            type(exc).__name__,
        )
        return False


def check_ollama() -> tuple[bool, bool]:
    """Check Ollama connectivity and installed model availability."""

    try:
        url = f"{OLLAMA_HOST.rstrip('/')}/api/tags"

        with urlopen(url, timeout=3.0) as response:
            payload = json.load(response)

        models = payload.get("models")

        if not isinstance(models, list):
            return False, False

        model_available = any(
            isinstance(item, dict)
            and MODEL in (item.get("name"), item.get("model"))
            for item in models
        )

        return True, model_available

    except Exception as exc:
        logger.warning(
            "Ollama readiness check failed: %s",
            type(exc).__name__,
        )
        return False, False


def get_dependency_checks() -> DependencyChecks:
    """Return the current availability of application dependencies."""

    database_ready = check_database()
    knowledge_ready = database_ready and check_knowledge_store()
    ollama_ready, model_ready = check_ollama()

    return DependencyChecks(
        database=database_ready,
        knowledge_store=knowledge_ready,
        ollama=ollama_ready,
        model=model_ready,
    )
