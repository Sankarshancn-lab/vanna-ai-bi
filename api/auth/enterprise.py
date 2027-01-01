"""Domain policy and deterministic, per-enrollment TOTP keys.

Only the random enrollment nonce is stored in SQLite. The master key is a
separate operator-managed secret, never emitted by the API.
"""

import base64
import hashlib
import hmac
import re
import secrets
from pathlib import Path

from api.auth.security import AuthError

EMAIL = re.compile(
    r"[a-z0-9][a-z0-9._+%-]{0,63}@(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z]{2,63}\Z"
)
DOMAIN = re.compile(r"(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z]{2,63}\Z")
PERSONAL = frozenset(
    {
        "gmail.com",
        "googlemail.com",
        "outlook.com",
        "hotmail.com",
        "live.com",
        "yahoo.com",
        "icloud.com",
        "aol.com",
        "proton.me",
        "protonmail.com",
        "yandex.com",
        "mail.com",
        "gmx.com",
        "rediffmail.com",
    }
)


def normalize_email(value: str) -> str:
    email = value.strip().lower()
    if len(email) > 254 or not EMAIL.fullmatch(email) or ".." in email:
        raise AuthError(422, "invalid_email", "Enter a valid work email address.")
    return email


def key_material(path: Path) -> bytes:
    try:
        with path.open("rb") as handle:
            raw = handle.read(33)
        if len(raw) != 32:
            raise ValueError("Invalid MFA key length")
        return raw
    except (OSError, ValueError) as exc:
        raise AuthError(
            503,
            "mfa_unavailable",
            "Authenticator security is unavailable. Contact your administrator.",
        ) from exc


def key_available(path: Path) -> bool:
    try:
        key_material(path)
    except AuthError:
        return False
    return True


def enrollment_nonce() -> str:
    return secrets.token_hex(32)


def totp_secret(master: bytes, user_id: str, nonce: str) -> bytes:
    return hmac.digest(
        master, f"metricloom/totp/v1/{user_id}/{nonce}".encode("ascii"), "sha256"
    )[:20]


def secret_text(secret: bytes) -> str:
    return base64.b32encode(secret).decode("ascii").rstrip("=")


def hotp(secret: bytes, counter: int, digits: int = 6) -> str:
    digest = hmac.digest(secret, counter.to_bytes(8, "big"), "sha1")
    offset = digest[-1] & 15
    value = int.from_bytes(digest[offset : offset + 4], "big") & 0x7FFFFFFF
    return str(value % (10**digits)).zfill(digits)


def match_step(secret: bytes, code: str, now: int, last_step: int) -> int | None:
    if not re.fullmatch(r"[0-9]{6}", code):
        return None
    current = now // 30
    matched = None
    for step in (current - 1, current, current + 1):
        if (
            step >= 0
            and step > last_step
            and hmac.compare_digest(hotp(secret, step), code)
        ):
            matched = step
    return matched


def recovery_digest(code: str) -> str:
    return hashlib.sha256(
        ("metricloom/recovery/v1/" + code.strip().lower()).encode("utf-8")
    ).hexdigest()


def domain_status(email: str, settings) -> str:
    domain = email.rsplit("@", 1)[1]
    if settings.enterprise_only and domain in PERSONAL:
        return "personal_blocked"
    if settings.allowed_domains and domain not in settings.allowed_domains:
        return "domain_blocked"
    if domain in settings.sso_domains:
        return "sso_required"
    return "password"


def check_password_policy(email: str | None, settings) -> None:
    if not email:
        if settings.enterprise_only or settings.allowed_domains:
            raise AuthError(403, "work_email_required", "Use your assigned work email.")
        return
    status = domain_status(email, settings)
    if status != "password":
        messages = {
            "personal_blocked": "This workspace requires a work email.",
            "domain_blocked": "This email domain is not permitted.",
            "sso_required": (
                "Enterprise SSO is required for this domain. "
                "Contact your administrator."
            ),
        }
        raise AuthError(403, status, messages[status])
