"""Local-first authentication settings; never use the business database."""

import os
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import urlsplit

from api.auth.enterprise import DOMAIN


@dataclass(frozen=True)
class AuthSettings:
    database: Path
    origins: frozenset[str]
    secure_cookie: bool = False
    absolute_seconds: int = 8 * 60 * 60
    idle_seconds: int = 30 * 60
    throttle_seconds: int = 300
    account_attempts: int = 5
    address_attempts: int = 40
    enterprise_only: bool = False
    allowed_domains: frozenset[str] = frozenset()
    sso_domains: frozenset[str] = frozenset()
    mfa_key_file: Path | None = None

    @property
    def key_path(self) -> Path:
        return self.mfa_key_file or self.database.with_name(
            self.database.name + ".mfa-key"
        )

    @property
    def trust_cookie_name(self) -> str:
        return "__Host-metricloom_trusted"

    @property
    def cookie_name(self) -> str:
        return (
            "__Host-metricloom_session" if self.secure_cookie else "metricloom_session"
        )

    @property
    def hosts(self) -> frozenset[str]:
        return frozenset(urlsplit(origin).netloc.lower() for origin in self.origins)


def load_settings() -> AuthSettings:
    """Default to loopback HTTP only. HTTPS deployments require explicit settings."""
    default = Path.home() / ".metricloom-bi" / "auth.sqlite3"
    database = Path(os.environ.get("METRICLOOM_AUTH_DB", str(default))).expanduser()
    secure = os.environ.get("METRICLOOM_SECURE_COOKIE", "0")
    if secure not in {"0", "1"}:
        raise ValueError("METRICLOOM_SECURE_COOKIE must be 0 or 1.")
    origins = frozenset(
        item.strip().rstrip("/")
        for item in os.environ.get(
            "METRICLOOM_AUTH_ORIGINS",
            "http://127.0.0.1:5173,http://localhost:5173,"
            "http://127.0.0.1:8000,http://localhost:8000",
        ).split(",")
        if item.strip()
    )
    if not origins:
        raise ValueError("At least one allowed application origin is required.")
    for origin in origins:
        parsed = urlsplit(origin)
        if (
            parsed.username
            or parsed.password
            or not parsed.hostname
            or parsed.path
            or parsed.query
            or parsed.fragment
            or (secure == "1" and parsed.scheme != "https")
            or (
                secure == "0"
                and (
                    parsed.scheme != "http"
                    or parsed.hostname not in {"localhost", "127.0.0.1", "::1"}
                )
            )
        ):
            raise ValueError(
                "Invalid authentication origin or cookie security configuration."
            )
    enterprise = os.environ.get("METRICLOOM_ENTERPRISE_ONLY", "0")
    if enterprise not in {"0", "1"}:
        raise ValueError("METRICLOOM_ENTERPRISE_ONLY must be 0 or 1.")

    def domains(name: str) -> frozenset[str]:
        values = frozenset(
            v.strip().lower() for v in os.environ.get(name, "").split(",") if v.strip()
        )
        if any(not DOMAIN.fullmatch(v) for v in values):
            raise ValueError(f"Invalid domain in {name}.")
        return values

    key = os.environ.get("METRICLOOM_MFA_KEY_FILE")
    return AuthSettings(
        database.resolve(),
        origins,
        secure == "1",
        enterprise_only=enterprise == "1",
        allowed_domains=domains("METRICLOOM_ALLOWED_DOMAINS"),
        sso_domains=domains("METRICLOOM_SSO_REQUIRED_DOMAINS"),
        mfa_key_file=Path(key).expanduser().resolve() if key else None,
    )
