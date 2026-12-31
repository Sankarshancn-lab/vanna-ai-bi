"""Password and opaque-session primitives using only the Python standard library."""

import hashlib
import hmac
import re
import secrets

ITERATIONS = 600_000
MIN_PASSWORD_LENGTH = 15
MAX_PASSWORD_LENGTH = 128
ROLES = frozenset({"admin", "analyst", "viewer"})
USERNAME = re.compile(r"[a-z0-9][a-z0-9._-]{2,31}\Z")
TOKEN = re.compile(r"[A-Za-z0-9_-]{43}\Z")


class AuthError(RuntimeError):
    def __init__(self, status: int, code: str, message: str, retry_after: int = 0):
        super().__init__(message)
        self.status = status
        self.code = code
        self.message = message
        self.retry_after = retry_after


def normalize_username(value: str) -> str:
    return value.strip().lower()


def validate_username(value: str) -> str:
    normalized = normalize_username(value)
    if not USERNAME.fullmatch(normalized):
        raise AuthError(
            422,
            "invalid_username",
            "Use 3–32 letters, digits, dots, underscores or hyphens.",
        )
    return normalized


def validate_password(password: str) -> None:
    if not MIN_PASSWORD_LENGTH <= len(password) <= MAX_PASSWORD_LENGTH:
        raise AuthError(422, "invalid_password", "Use a password of 15–128 characters.")
    if len(password.encode("utf-8")) > 512:
        raise AuthError(422, "invalid_password", "The password is too long.")


def _derive(password: str, salt: bytes) -> bytes:
    return hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, ITERATIONS)


def hash_password(password: str) -> str:
    validate_password(password)
    salt = secrets.token_bytes(32)
    return f"pbkdf2_sha256${ITERATIONS}${salt.hex()}${_derive(password, salt).hex()}"


def verify_password(password: str, encoded: str) -> bool:
    try:
        scheme, rounds, salt_hex, expected_hex = encoded.split("$")
        salt, expected = bytes.fromhex(salt_hex), bytes.fromhex(expected_hex)
        if (
            scheme != "pbkdf2_sha256"
            or int(rounds) != ITERATIONS
            or len(salt) != 32
            or len(expected) != 32
            or len(password) > MAX_PASSWORD_LENGTH
            or len(password.encode("utf-8")) > 512
        ):
            return False
        return hmac.compare_digest(_derive(password, salt), expected)
    except (ValueError, UnicodeError):
        return False


# A nonexistent username takes the same password-derivation path as a valid user.
DUMMY_HASH = hash_password(secrets.token_urlsafe(32))


def new_token() -> str:
    return secrets.token_urlsafe(32)


def token_digest(token: str | None) -> str | None:
    if not token or not TOKEN.fullmatch(token):
        return None
    return hashlib.sha256(token.encode("ascii")).hexdigest()


def check_csrf(supplied: str | None, expected: str) -> bool:
    return bool(
        supplied
        and TOKEN.fullmatch(supplied)
        and hmac.compare_digest(supplied, expected)
    )
