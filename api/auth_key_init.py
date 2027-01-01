"""Initialize the separate MFA derivation key before enabling authenticator MFA."""

import os
import secrets
import sqlite3

from api.auth.settings import load_settings


def main() -> None:
    settings = load_settings()
    path = settings.key_path
    if path.exists():
        print("MFA key already exists; not replaced.")
        return
    if settings.database.exists():
        with sqlite3.connect(settings.database.as_uri() + "?mode=ro", uri=True) as conn:
            table = conn.execute(
                "SELECT 1 FROM sqlite_master WHERE name='mfa_credentials'"
            ).fetchone()
            if (
                table
                and conn.execute("SELECT 1 FROM mfa_credentials LIMIT 1").fetchone()
            ):
                raise SystemExit(
                    "MFA key missing with enrolled accounts. "
                    "Restore the protected key backup."
                )
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    try:
        fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    except FileExistsError:
        print("MFA key already exists; not replaced.")
        return
    with os.fdopen(fd, "wb") as handle:
        handle.write(secrets.token_bytes(32))
        handle.flush()
        os.fsync(handle.fileno())
    print("MFA key created. Keep a private, protected backup; do not share it.")
    print("Restart the backend if necessary, then configure MFA in Profile.")


if __name__ == "__main__":
    main()
