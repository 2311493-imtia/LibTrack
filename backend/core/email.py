"""The single email-normalisation function used everywhere an email is stored
or looked up (signup, login, scripts/create_admin.py, test fixtures).

normalize_email():
  1. strips leading/trailing whitespace
  2. validates the address with email-validator (via Pydantic's EmailStr),
     which also canonicalises it: international domains in ASCII form
     (xn--...) become Unicode, and the local part is Unicode-NFC normalised
  3. lower-cases the whole address
  4. enforces the 254-character limit

Because every path uses this function, the same mailbox always maps to the
same stored value, so duplicate checks and logins agree.

This module imports no database code, so CLI scripts can use it before the
database configuration has been checked.
"""

from pydantic import EmailStr, TypeAdapter, ValidationError

MAX_EMAIL_LENGTH = 254

_email_adapter = TypeAdapter(EmailStr)


class InvalidEmailError(ValueError):
    """Raised when a value is not a valid email address."""


def normalize_email(raw: str) -> str:
    """Return the canonical stored form of an email, or raise InvalidEmailError."""
    if not isinstance(raw, str):
        raise InvalidEmailError("Email must be a string")
    value = raw.strip()
    if not value or len(value) > MAX_EMAIL_LENGTH:
        raise InvalidEmailError("Invalid email address")
    try:
        canonical = _email_adapter.validate_python(value)
    except ValidationError:
        raise InvalidEmailError("Invalid email address") from None
    canonical = canonical.lower()
    if len(canonical) > MAX_EMAIL_LENGTH:
        raise InvalidEmailError("Invalid email address")
    return canonical


def normalize_email_for_lookup(raw: str) -> str:
    """Normalise an email typed at login.

    Valid addresses get exactly the same canonical form as at signup. An
    invalid address can never match a stored account (stored emails are
    always valid and canonical), so it is only trimmed, lower-cased and
    truncated for the audit log; login then fails with the generic 401
    instead of a 422 that would hint at what went wrong.
    """
    try:
        return normalize_email(raw)
    except InvalidEmailError:
        return str(raw).strip().lower()[:MAX_EMAIL_LENGTH]
