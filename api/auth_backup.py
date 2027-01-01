"""Create a consistent, private SQLite identity snapshot before schema upgrades."""

import os
import sqlite3
from datetime import datetime
from pathlib import Path

from api.auth.settings import load_settings


def main() -> None:
    source = load_settings().database
    if not source.is_file():
        print("No existing identity database; no backup required.")
        return
    directory = Path.home() / "MetricLoom-BI-backups"
    directory.mkdir(mode=0o700, exist_ok=True)
    dest = (
        directory / f"identity-before-portal-{datetime.now():%Y%m%d-%H%M%S-%f}.sqlite3"
    )
    fd = os.open(dest, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    os.close(fd)
    try:
        with sqlite3.connect(source.as_uri() + "?mode=ro", uri=True) as original:
            if (
                original.execute(
                    "SELECT 1 FROM sqlite_master WHERE type='table' "
                    "AND name='auth_meta'"
                ).fetchone()
                is None
            ):
                raise RuntimeError("Not a recognized MetricLoom identity database.")
            if [
                row[0] for row in original.execute("SELECT version FROM auth_meta")
            ] not in ([1], [2], [3]):
                raise RuntimeError("Unsupported identity schema version.")
            with sqlite3.connect(dest) as backup:
                original.backup(backup)
                if backup.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
                    raise RuntimeError("Identity backup integrity check failed.")
    except BaseException:
        dest.unlink(missing_ok=True)
        raise
    print(f"Identity backup verified: {dest}")
    print("Contains private identity data. Keep it protected; do not upload or commit.")


if __name__ == "__main__":
    main()
