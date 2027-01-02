"""Resolve immutable workspace datasets without global selection or user paths."""
from contextlib import closing, contextmanager
from pathlib import Path

from fastapi import HTTPException

from api.dataset_library import ORIGINAL_ID, library_root, safe_path, read_database

DATASET_PATTERN = r"^(superstore|[a-f0-9]{8}-[a-f0-9]{4}-[a-f0-9]{4}-[a-f0-9]{4}-[a-f0-9]{12})$"


def ensure_dataset(identity: Path, dataset_id: str) -> None:
    if dataset_id != ORIGINAL_ID:
        safe_path(library_root(identity), dataset_id)


@contextmanager
def imported_connection(identity: Path, dataset_id: str):
    """Caller authenticates first; unknown IDs never use the original database."""
    with closing(read_database(safe_path(library_root(identity), dataset_id))) as conn:
        yield conn
