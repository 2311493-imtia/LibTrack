"""Audit logging.

log_event() adds an AuditLog row to the caller's session; the caller commits,
so the event is saved atomically with the change it describes.

Secrets are never stored: any details key whose name contains password, hash,
token, secret or pepper (at any depth), or any value that looks like an
Argon2 hash, makes log_event() raise AuditSecretError, so mistakes are caught
by the tests instead of silently leaking.

This module imports models lazily so CLI scripts can import it before the
database configuration has been checked.
"""

from typing import Any, Mapping

from fastapi import Request

from core.security import is_sensitive_key

USER_AGENT_MAX = 512


class AuditSecretError(ValueError):
    """Raised when audit details would contain a secret."""


def _check_no_secrets(value: Any, path: str = "details") -> None:
    if isinstance(value, Mapping):
        for key, item in value.items():
            if is_sensitive_key(key):
                raise AuditSecretError(f"Audit {path} must not contain key {key!r}")
            _check_no_secrets(item, f"{path}.{key}")
    elif isinstance(value, (list, tuple)):
        for i, item in enumerate(value):
            _check_no_secrets(item, f"{path}[{i}]")
    elif isinstance(value, str) and value.startswith("$argon2"):
        raise AuditSecretError(f"Audit {path} must not contain a password hash")


def log_event(
    db,
    action: str,
    *,
    request: Request | None = None,
    actor_id: int | None = None,
    target_type: str | None = None,
    target_id: Any = None,
    details: Mapping[str, Any] | None = None,
    ip: str | None = None,
    user_agent: str | None = None,
):
    from core.client_ip import client_ip, user_agent as request_user_agent
    from models.audit_log import AuditLog

    if details is not None:
        _check_no_secrets(details)

    if request is not None:
        ip = ip or client_ip(request)
        user_agent = user_agent or request_user_agent(request)

    entry = AuditLog(
        action=action,
        actor_id=actor_id,
        target_type=target_type,
        target_id=None if target_id is None else str(target_id)[:64],
        ip=ip,
        user_agent=user_agent[:USER_AGENT_MAX] if user_agent else None,
        details=dict(details) if details is not None else None,
    )
    db.add(entry)
    return entry
