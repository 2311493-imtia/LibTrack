"""Login sessions and refresh-token rotation.

A login creates one UserSession and its first RefreshToken. The raw refresh
token is returned to the caller exactly once (to put in an HttpOnly cookie);
only its SHA-256 hash is stored.

Rules
-----
* Idle expiry: a refresh token lives REFRESH_TOKEN_DAYS (default 7), but never
  beyond its session's absolute expiry (SESSION_MAX_DAYS, default 30).
* Rotation: every refresh marks the presented token rotated with an atomic
  `UPDATE ... WHERE rotated_at IS NULL`; only the request that changes exactly
  one row may issue the next token. A concurrent loser is treated as reuse.
* Reuse detection: presenting an already-rotated token revokes the whole
  session (reason "reuse_detected") and is audited.
* At most MAX_ACTIVE_SESSIONS active sessions per user; creating another
  revokes the oldest (reason "session_limit"), audited. The user's row is
  locked first (SELECT ... FOR UPDATE on PostgreSQL) so concurrent logins
  cannot both slip under the limit.
* Banned users cannot refresh; their session is revoked (reason "banned").

Security-critical revocations (reuse, banned) are committed by this module
before the error is raised, so a caller that simply turns the error into an
HTTP response can never lose them. Everything else is left for the caller to
commit together with its own changes.
"""

import hashlib
import secrets
from datetime import datetime, timedelta, timezone

from sqlalchemy import select, update

from core.audit import log_event
from core.config import get_settings
from models.session import RefreshToken, UserSession
from models.user import User, utcnow

MAX_ACTIVE_SESSIONS = 10
REFRESH_TOKEN_BYTES = 32            # 256 bits of randomness
_MIN_TOKEN_LENGTH = 32              # anything shorter cannot be one of ours
_MAX_TOKEN_LENGTH = 256             # don't hash arbitrarily large input
USER_AGENT_MAX = 512


# ---------------------------------------------------------------------------
# Errors (the endpoint layer maps these to HTTP responses)
# ---------------------------------------------------------------------------
class SessionError(Exception):
    """Base class; never carries the token or its hash."""


class InvalidRefreshToken(SessionError):
    """Missing, malformed or unknown refresh token."""


class ExpiredRefreshToken(SessionError):
    """The refresh token or its session has expired."""


class RevokedSession(SessionError):
    """The session was already revoked (logout, admin, reuse, ...)."""


class RefreshTokenReuse(SessionError):
    """A rotated token was presented again; the session has been revoked."""


class SessionUserBanned(SessionError):
    """The account is banned; the session has been revoked."""


# ---------------------------------------------------------------------------
# Token helpers
# ---------------------------------------------------------------------------
def generate_refresh_token() -> str:
    return secrets.token_urlsafe(REFRESH_TOKEN_BYTES)


def hash_refresh_token(token: str) -> str:
    """SHA-256 hex. A plain hash is enough: tokens are 256-bit random values."""
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def as_utc(value: datetime | None) -> datetime | None:
    """SQLite returns naive datetimes (stored in UTC); PostgreSQL returns aware ones."""
    if value is None:
        return None
    return value.replace(tzinfo=timezone.utc) if value.tzinfo is None else value.astimezone(timezone.utc)


def is_session_active(session: UserSession | None, now: datetime | None = None) -> bool:
    now = now or utcnow()
    return (
        session is not None
        and session.revoked_at is None
        and as_utc(session.expires_at) > now
    )


def _new_token_row(session: UserSession, now: datetime) -> tuple[RefreshToken, str]:
    raw = generate_refresh_token()
    idle_expiry = now + timedelta(days=get_settings().refresh_token_days)
    row = RefreshToken(
        session_id=session.id,
        token_hash=hash_refresh_token(raw),
        created_at=now,
        expires_at=min(idle_expiry, as_utc(session.expires_at)),
    )
    return row, raw


# ---------------------------------------------------------------------------
# Revocation
# ---------------------------------------------------------------------------
def revoke_session(db, session: UserSession, reason: str, *, actor_id=None,
                   request=None, now: datetime | None = None) -> bool:
    """Revoke one session. Returns False if it was already revoked (no-op).

    Audited as "logout" for reason "logout", otherwise "session_revoked".
    The caller commits.
    """
    if session.revoked_at is not None:
        return False
    session.revoked_at = now or utcnow()
    session.revoked_reason = reason
    log_event(
        db, "logout" if reason == "logout" else "session_revoked",
        request=request, actor_id=actor_id, target_type="session", target_id=session.id,
        details={"session_id": session.id, "user_id": session.user_id, "reason": reason},
    )
    return True


def revoke_user_sessions(db, user_id: int, reason: str, *, except_session_id=None,
                         actor_id=None, request=None, now: datetime | None = None) -> int:
    """Revoke all of a user's active sessions (optionally keeping one). Caller commits."""
    now = now or utcnow()
    count = 0
    for session in list_active_sessions(db, user_id, now=now):
        if session.id != except_session_id and revoke_session(
            db, session, reason, actor_id=actor_id, request=request, now=now
        ):
            count += 1
    return count


def list_active_sessions(db, user_id: int, now: datetime | None = None) -> list[UserSession]:
    """The user's sessions that are neither revoked nor expired, newest activity first."""
    now = now or utcnow()
    rows = db.execute(
        select(UserSession)
        .where(UserSession.user_id == user_id, UserSession.revoked_at.is_(None))
        .order_by(UserSession.last_used_at.desc(), UserSession.id.desc())
    ).scalars().all()
    return [s for s in rows if as_utc(s.expires_at) > now]


def refresh_token_expires_at(db, raw_token: str) -> datetime | None:
    """Expiry of a freshly issued token (used for the cookie's Max-Age)."""
    return db.execute(
        select(RefreshToken.expires_at).where(RefreshToken.token_hash == hash_refresh_token(raw_token))
    ).scalar_one_or_none()


def find_session_by_refresh_token(db, raw_token) -> UserSession | None:
    """Look up the session a refresh token belongs to, without rotating it (logout)."""
    if not isinstance(raw_token, str) or not _MIN_TOKEN_LENGTH <= len(raw_token) <= _MAX_TOKEN_LENGTH:
        return None
    token = db.execute(
        select(RefreshToken).where(RefreshToken.token_hash == hash_refresh_token(raw_token))
    ).scalar_one_or_none()
    return db.get(UserSession, token.session_id) if token is not None else None


# ---------------------------------------------------------------------------
# Login: create a session
# ---------------------------------------------------------------------------
def create_session(db, user: User, *, ip: str | None = None, user_agent: str | None = None,
                   request=None, now: datetime | None = None) -> tuple[UserSession, str]:
    """Create a session + first refresh token. Returns (session, raw_token).

    Enforces the active-session limit by revoking the oldest sessions.
    The caller commits (together with its login audit entry).
    """
    now = now or utcnow()

    # Serialise concurrent logins of the same user (row lock on PostgreSQL;
    # SQLite serialises writers itself and ignores FOR UPDATE).
    db.execute(select(User.id).where(User.id == user.id).with_for_update()).first()

    active = list_active_sessions(db, user.id, now=now)
    if len(active) >= MAX_ACTIVE_SESSIONS:
        oldest_first = sorted(active, key=lambda s: (as_utc(s.created_at), s.id))
        for old in oldest_first[: len(active) - MAX_ACTIVE_SESSIONS + 1]:
            revoke_session(db, old, "session_limit", actor_id=user.id, request=request, now=now)

    session = UserSession(
        user_id=user.id,
        created_at=now,
        last_used_at=now,
        expires_at=now + timedelta(days=get_settings().session_max_days),
        created_ip=ip,
        last_ip=ip,
        user_agent=user_agent[:USER_AGENT_MAX] if user_agent else None,
    )
    db.add(session)
    db.flush()

    token_row, raw = _new_token_row(session, now)
    db.add(token_row)
    db.flush()
    return session, raw


# ---------------------------------------------------------------------------
# Refresh: rotate a token
# ---------------------------------------------------------------------------
def _claim_token(db, token_id: int, now: datetime) -> bool:
    """Atomically mark a token rotated. True only for the single winner."""
    result = db.execute(
        update(RefreshToken)
        .where(RefreshToken.id == token_id, RefreshToken.rotated_at.is_(None))
        .values(rotated_at=now)
        .execution_options(synchronize_session=False)
    )
    return result.rowcount == 1


def _revoke_and_commit(db, session: UserSession, reason: str, action: str | None,
                       request, now: datetime) -> None:
    """Revoke + audit + COMMIT, used before raising security errors."""
    db.rollback()                                   # drop anything half-done in this request
    session = db.get(UserSession, session.id)
    if session is not None and session.revoked_at is None:
        session.revoked_at = now
        session.revoked_reason = reason
    if action:
        log_event(db, action, request=request, actor_id=None, target_type="session",
                  target_id=session.id if session else None,
                  details={"session_id": session.id if session else None,
                           "user_id": session.user_id if session else None, "reason": reason})
    db.commit()


def rotate_refresh_token(db, raw_token, *, ip: str | None = None, user_agent: str | None = None,
                         request=None, now: datetime | None = None
                         ) -> tuple[UserSession, str, User]:
    """Exchange a valid refresh token for a new one. Returns (session, new_raw_token, user).

    Raises InvalidRefreshToken, ExpiredRefreshToken, RevokedSession,
    RefreshTokenReuse or SessionUserBanned. On success the caller commits.
    """
    now = now or utcnow()
    if not isinstance(raw_token, str) or not _MIN_TOKEN_LENGTH <= len(raw_token) <= _MAX_TOKEN_LENGTH:
        raise InvalidRefreshToken()

    token = db.execute(
        select(RefreshToken).where(RefreshToken.token_hash == hash_refresh_token(raw_token))
    ).scalar_one_or_none()
    if token is None:
        raise InvalidRefreshToken()

    session = db.get(UserSession, token.session_id)
    if session is None:
        raise InvalidRefreshToken()
    if session.revoked_at is not None:
        raise RevokedSession()

    # Reuse of an already-rotated token: kill the whole session.
    if token.rotated_at is not None:
        _revoke_and_commit(db, session, "reuse_detected", "refresh_token_reuse", request, now)
        raise RefreshTokenReuse()

    if as_utc(token.expires_at) <= now or as_utc(session.expires_at) <= now:
        raise ExpiredRefreshToken()

    user = db.get(User, session.user_id)
    if user is None:
        raise InvalidRefreshToken()
    if user.is_banned:
        _revoke_and_commit(db, session, "banned", "session_revoked", request, now)
        raise SessionUserBanned()

    # Only one request can rotate this token; a concurrent loser is reuse.
    if not _claim_token(db, token.id, now):
        _revoke_and_commit(db, session, "reuse_detected", "refresh_token_reuse", request, now)
        raise RefreshTokenReuse()

    new_row, new_raw = _new_token_row(session, now)
    db.add(new_row)
    db.flush()
    db.execute(
        update(RefreshToken)
        .where(RefreshToken.id == token.id)
        .values(replaced_by_id=new_row.id)
        .execution_options(synchronize_session=False)
    )
    session.last_used_at = now
    session.last_ip = ip
    if user_agent:
        session.user_agent = user_agent[:USER_AGENT_MAX]
    db.flush()
    return session, new_raw, user
