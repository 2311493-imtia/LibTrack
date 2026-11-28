"""Password hashing (Argon2id + pepper) and JWT access tokens."""

import hashlib
import hmac
import uuid
from datetime import datetime, timedelta, timezone
from typing import Any, Mapping

import jwt
from pwdlib import PasswordHash
from pwdlib.hashers.argon2 import Argon2Hasher

from core.config import JWT_ALGORITHM, JWT_ISSUER, Settings, get_settings

# ---------------------------------------------------------------------------
# Passwords
# ---------------------------------------------------------------------------
PASSWORD_MIN_LENGTH = 8
PASSWORD_MAX_LENGTH = 128

# Argon2Hasher defaults to Type.ID (Argon2id), t=3, m=64 MiB, p=4.
_password_hash = PasswordHash((Argon2Hasher(),))


def password_problem(password: str | None) -> str | None:
    """Return a human-readable reason the password is too weak, or None if OK."""
    if not password or not password.strip():
        return "Password is required."
    if len(password) < PASSWORD_MIN_LENGTH:
        return f"Password must be at least {PASSWORD_MIN_LENGTH} characters."
    if len(password) > PASSWORD_MAX_LENGTH:
        return f"Password must be at most {PASSWORD_MAX_LENGTH} characters."
    if not any(ch.isalpha() for ch in password):
        return "Password must contain at least one letter."
    if not any(ch.isdigit() for ch in password):
        return "Password must contain at least one digit."
    return None


def _apply_pepper(password: str, pepper: str) -> str:
    """HMAC-SHA256 the password with the server-side pepper before hashing.

    The pepper lives only in the environment, so a leaked database alone is
    not enough to brute-force the hashes.
    """
    return hmac.new(pepper.encode("utf-8"), password.encode("utf-8"), hashlib.sha256).hexdigest()


def hash_password(password: str, pepper: str | None = None) -> str:
    pepper = pepper if pepper is not None else get_settings().password_pepper
    return _password_hash.hash(_apply_pepper(password, pepper))


def verify_password(password: str, hashed: str, pepper: str | None = None) -> bool:
    pepper = pepper if pepper is not None else get_settings().password_pepper
    try:
        return _password_hash.verify(_apply_pepper(password, pepper), hashed)
    except Exception:  # malformed hash etc. -> treat as mismatch
        return False


_dummy_hash: str | None = None


def dummy_verify(password: str) -> None:
    """Spend the same time as a real verification (for unknown emails).

    Prevents attackers from discovering which emails are registered by
    measuring login response times.
    """
    global _dummy_hash
    if _dummy_hash is None:
        _dummy_hash = _password_hash.hash("dummy-password-for-timing-only")
    _password_hash.verify(_apply_pepper(password, get_settings().password_pepper), _dummy_hash)


# ---------------------------------------------------------------------------
# JWT access tokens
# ---------------------------------------------------------------------------
ACCESS_TOKEN_TYPE = "access"
# "sid" ties every access token to a login session, so logging out or revoking
# the session invalidates the access token immediately (checked in core/deps.py).
REQUIRED_CLAIMS = ["exp", "iat", "sub", "iss", "type", "jti", "sid"]


def create_access_token(
    user: Any,
    session_id: int,
    settings: Settings | None = None,
    now: datetime | None = None,
) -> tuple[str, int]:
    """Return (token, expires_in_seconds) for a user (needs .id and .role) and session."""
    settings = settings or get_settings()
    now = now or datetime.now(timezone.utc)
    lifetime = timedelta(minutes=settings.access_token_minutes)
    payload = {
        "sub": str(user.id),
        "sid": str(session_id),
        "role": user.role,  # informational only; authorization uses the DB role
        "type": ACCESS_TOKEN_TYPE,
        "iss": JWT_ISSUER,
        "iat": int(now.timestamp()),
        "exp": int((now + lifetime).timestamp()),
        "jti": uuid.uuid4().hex,
    }
    token = jwt.encode(payload, settings.jwt_secret, algorithm=JWT_ALGORITHM)
    return token, int(lifetime.total_seconds())


def decode_access_token(token: str, settings: Settings | None = None) -> Mapping[str, Any]:
    """Verify signature, algorithm, issuer, expiry and token type.

    Raises jwt.InvalidTokenError on any problem.
    """
    settings = settings or get_settings()
    payload = jwt.decode(
        token,
        settings.jwt_secret,
        algorithms=[JWT_ALGORITHM],  # fixed list: rejects alg=none / alg switching
        issuer=JWT_ISSUER,
        options={"require": REQUIRED_CLAIMS},
        leeway=0,
    )
    if payload.get("type") != ACCESS_TOKEN_TYPE:
        raise jwt.InvalidTokenError("Wrong token type")
    return payload


# ---------------------------------------------------------------------------
# Redaction helpers
# ---------------------------------------------------------------------------
SENSITIVE_KEY_PARTS = ("password", "hash", "token", "secret", "pepper")


def is_sensitive_key(key: Any) -> bool:
    k = str(key).lower()
    return any(part in k for part in SENSITIVE_KEY_PARTS)


def redact(value: Any) -> Any:
    """Copy of value with every sensitive dict key's value replaced."""
    if isinstance(value, Mapping):
        return {k: ("[redacted]" if is_sensitive_key(k) else redact(v)) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [redact(v) for v in value]
    return value
