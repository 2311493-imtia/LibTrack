"""Tests for core/sessions.py: session creation, rotation, expiry, revocation,
reuse detection and the 10-session limit (in-memory SQLite only)."""

import json
import re
from datetime import datetime, timedelta, timezone

import pytest
from sqlalchemy import text

import core.sessions as sessions_module
from core.config import ConfigError, load_settings
from core.sessions import (
    MAX_ACTIVE_SESSIONS,
    ExpiredRefreshToken,
    InvalidRefreshToken,
    RefreshTokenReuse,
    RevokedSession,
    SessionUserBanned,
    as_utc,
    create_session,
    generate_refresh_token,
    hash_refresh_token,
    is_session_active,
    list_active_sessions,
    revoke_session,
    revoke_user_sessions,
    rotate_refresh_token,
)
from models.audit_log import AuditLog
from models.session import RefreshToken, UserSession

T0 = datetime(2026, 1, 1, 12, 0, tzinfo=timezone.utc)
DAY = timedelta(days=1)


@pytest.fixture()
def user(create_user):
    return create_user(email="sam@example.com")


def login(db, user, now=T0, **kw):
    session, raw = create_session(db, user, now=now, **kw)
    db.commit()
    return session, raw


def tokens_of(db, session):
    return db.query(RefreshToken).filter_by(session_id=session.id).order_by(RefreshToken.id).all()


def audits(db, action=None):
    q = db.query(AuditLog)
    return (q.filter_by(action=action) if action else q).order_by(AuditLog.id).all()


def every_value_in_db(db) -> str:
    """All values of every row in every table, as one string."""
    out = []
    for table in ("users", "user_sessions", "refresh_tokens", "audit_logs"):
        for row in db.execute(text(f"SELECT * FROM {table}")):
            out.append(" ".join(repr(v) for v in row))
    return "\n".join(out)


# =============================================================================
# Token helpers
# =============================================================================

def test_generated_tokens_are_random_and_url_safe():
    tokens = {generate_refresh_token() for _ in range(50)}
    assert len(tokens) == 50
    assert all(re.fullmatch(r"[A-Za-z0-9_-]{43}", t) for t in tokens)


def test_hash_is_sha256_hex_and_never_the_token():
    t = generate_refresh_token()
    h = hash_refresh_token(t)
    assert re.fullmatch(r"[0-9a-f]{64}", h) and h != t
    assert hash_refresh_token(t) == h


def test_as_utc_handles_naive_and_aware():
    naive = datetime(2026, 1, 1, 12, 0)
    assert as_utc(naive) == T0
    assert as_utc(T0) == T0
    assert as_utc(None) is None


# =============================================================================
# Session creation
# =============================================================================

def test_create_session_stores_only_the_hash(db_session, user):
    session, raw = login(db_session, user, ip="203.0.113.5", user_agent="pytest-browser")
    [token] = tokens_of(db_session, session)
    assert token.token_hash == hash_refresh_token(raw)
    assert raw not in every_value_in_db(db_session)


def test_create_session_lifetimes_and_metadata(db_session, user):
    session, _ = login(db_session, user, ip="203.0.113.5", user_agent="x" * 600)
    [token] = tokens_of(db_session, session)
    assert as_utc(session.created_at) == T0 and as_utc(session.last_used_at) == T0
    assert as_utc(session.expires_at) == T0 + 30 * DAY          # absolute cap
    assert as_utc(token.expires_at) == T0 + 7 * DAY             # idle lifetime
    assert session.created_ip == session.last_ip == "203.0.113.5"
    assert len(session.user_agent) == 512
    assert session.revoked_at is None and token.rotated_at is None


def test_lifetimes_follow_config(db_session, user, set_env):
    set_env(REFRESH_TOKEN_DAYS="2", SESSION_MAX_DAYS="3")
    session, _ = login(db_session, user)
    [token] = tokens_of(db_session, session)
    assert as_utc(session.expires_at) == T0 + 3 * DAY
    assert as_utc(token.expires_at) == T0 + 2 * DAY


# =============================================================================
# Rotation
# =============================================================================

def test_rotation_issues_new_token_and_links_chain(db_session, user):
    session, raw1 = login(db_session, user)
    s2, raw2, u = rotate_refresh_token(db_session, raw1, ip="198.51.100.9", user_agent="new-ua", now=T0 + DAY)
    db_session.commit()
    assert s2.id == session.id and u.id == user.id and raw2 != raw1
    old, new = tokens_of(db_session, session)
    assert as_utc(old.rotated_at) == T0 + DAY and old.replaced_by_id == new.id
    assert new.token_hash == hash_refresh_token(raw2) and new.rotated_at is None
    assert as_utc(new.expires_at) == T0 + 8 * DAY
    db_session.refresh(session)
    assert as_utc(session.last_used_at) == T0 + DAY
    assert session.last_ip == "198.51.100.9" and session.user_agent == "new-ua"


def test_rotation_never_extends_absolute_expiry(db_session, user):
    session, raw = login(db_session, user)
    for day in (6, 12, 18, 24, 29):                 # keep refreshing inside the idle window
        _, raw, _ = rotate_refresh_token(db_session, raw, now=T0 + day * DAY)
        db_session.commit()
    latest = tokens_of(db_session, session)[-1]
    assert as_utc(latest.expires_at) == T0 + 30 * DAY        # capped at the session's expiry
    with pytest.raises(ExpiredRefreshToken):
        rotate_refresh_token(db_session, raw, now=T0 + 30 * DAY)


def test_rotated_token_not_stored_raw(db_session, user):
    _, raw1 = login(db_session, user)
    _, raw2, _ = rotate_refresh_token(db_session, raw1, now=T0 + DAY)
    db_session.commit()
    dump = every_value_in_db(db_session)
    assert raw1 not in dump and raw2 not in dump


# =============================================================================
# Reuse detection
# =============================================================================

def test_reusing_rotated_token_revokes_whole_session(db_session, user):
    session, raw1 = login(db_session, user)
    _, raw2, _ = rotate_refresh_token(db_session, raw1, now=T0 + DAY)
    db_session.commit()

    with pytest.raises(RefreshTokenReuse):
        rotate_refresh_token(db_session, raw1, now=T0 + 2 * DAY)    # stolen old token replayed

    db_session.expire_all()
    s = db_session.get(UserSession, session.id)
    assert s.revoked_reason == "reuse_detected" and as_utc(s.revoked_at) == T0 + 2 * DAY
    with pytest.raises(RevokedSession):                                # the newest token is dead too
        rotate_refresh_token(db_session, raw2, now=T0 + 2 * DAY)


def test_reuse_revocation_is_committed_by_the_service(db_session, user):
    session, raw1 = login(db_session, user)
    rotate_refresh_token(db_session, raw1, now=T0 + DAY)
    db_session.commit()
    with pytest.raises(RefreshTokenReuse):
        rotate_refresh_token(db_session, raw1, now=T0 + 2 * DAY)
    db_session.rollback()                    # a careless caller rolls back: revocation must survive
    assert db_session.get(UserSession, session.id).revoked_reason == "reuse_detected"


def test_reuse_is_audited_without_secrets(db_session, user):
    session, raw1 = login(db_session, user)
    _, raw2, _ = rotate_refresh_token(db_session, raw1, now=T0 + DAY)
    db_session.commit()
    with pytest.raises(RefreshTokenReuse):
        rotate_refresh_token(db_session, raw1, now=T0 + 2 * DAY)
    [entry] = audits(db_session, "refresh_token_reuse")
    assert entry.target_type == "session" and entry.target_id == str(session.id)
    assert entry.details == {"session_id": session.id, "user_id": user.id, "reason": "reuse_detected"}
    text_ = json.dumps(entry.details) + repr(entry.user_agent) + repr(entry.ip)
    assert raw1 not in text_ and raw2 not in text_ and hash_refresh_token(raw1) not in text_


def test_concurrent_rotation_only_one_wins(db_session, user):
    """Two requests read the same unrotated token; only the first atomic claim succeeds."""
    session, raw = login(db_session, user)
    [token] = tokens_of(db_session, session)
    assert sessions_module._claim_token(db_session, token.id, T0 + DAY) is True
    assert sessions_module._claim_token(db_session, token.id, T0 + DAY) is False
    db_session.rollback()


def test_losing_a_rotation_race_is_treated_as_reuse(db_session, user, monkeypatch):
    session, raw = login(db_session, user)
    monkeypatch.setattr(sessions_module, "_claim_token", lambda *a, **k: False)  # the other request won
    with pytest.raises(RefreshTokenReuse):
        rotate_refresh_token(db_session, raw, now=T0 + DAY)
    db_session.expire_all()
    assert db_session.get(UserSession, session.id).revoked_reason == "reuse_detected"
    assert len(tokens_of(db_session, session)) == 1            # no second token was issued


# =============================================================================
# Rejections
# =============================================================================

@pytest.mark.parametrize("bad", [None, "", "short", "x" * 31, "x" * 257, 12345, b"bytes" * 10])
def test_malformed_tokens_rejected(db_session, bad):
    with pytest.raises(InvalidRefreshToken):
        rotate_refresh_token(db_session, bad, now=T0)


def test_unknown_token_rejected(db_session, user):
    login(db_session, user)
    with pytest.raises(InvalidRefreshToken):
        rotate_refresh_token(db_session, generate_refresh_token(), now=T0)


def test_idle_expired_token_rejected_but_session_not_revoked(db_session, user):
    session, raw = login(db_session, user)
    with pytest.raises(ExpiredRefreshToken):
        rotate_refresh_token(db_session, raw, now=T0 + 7 * DAY)        # exactly at expiry
    db_session.rollback()
    assert db_session.get(UserSession, session.id).revoked_at is None


def test_token_just_before_expiry_accepted(db_session, user):
    _, raw = login(db_session, user)
    rotate_refresh_token(db_session, raw, now=T0 + 7 * DAY - timedelta(seconds=1))


def test_revoked_session_rejected(db_session, user):
    session, raw = login(db_session, user)
    revoke_session(db_session, session, "logout", actor_id=user.id, now=T0)
    db_session.commit()
    with pytest.raises(RevokedSession):
        rotate_refresh_token(db_session, raw, now=T0 + DAY)


def test_banned_user_cannot_refresh_and_session_is_revoked(db_session, user):
    session, raw = login(db_session, user)
    user.is_banned = True
    db_session.commit()
    with pytest.raises(SessionUserBanned):
        rotate_refresh_token(db_session, raw, now=T0 + DAY)
    db_session.rollback()
    assert db_session.get(UserSession, session.id).revoked_reason == "banned"
    assert len(tokens_of(db_session, session)) == 1


def test_errors_never_contain_token(db_session, user):
    _, raw = login(db_session, user)
    rotate_refresh_token(db_session, raw, now=T0 + DAY)
    db_session.commit()
    with pytest.raises(RefreshTokenReuse) as exc:
        rotate_refresh_token(db_session, raw, now=T0 + 2 * DAY)
    assert raw not in repr(exc.value) and hash_refresh_token(raw) not in repr(exc.value)


# =============================================================================
# Revocation and listing
# =============================================================================

def test_revoke_session_audits_logout(db_session, user):
    session, _ = login(db_session, user)
    assert revoke_session(db_session, session, "logout", actor_id=user.id, now=T0 + DAY) is True
    db_session.commit()
    assert session.revoked_reason == "logout" and as_utc(session.revoked_at) == T0 + DAY
    [entry] = audits(db_session, "logout")
    assert entry.actor_id == user.id and entry.target_id == str(session.id)


def test_revoke_session_is_idempotent(db_session, user):
    session, _ = login(db_session, user)
    revoke_session(db_session, session, "user_revoked", actor_id=user.id, now=T0)
    db_session.commit()
    assert revoke_session(db_session, session, "logout", actor_id=user.id, now=T0 + DAY) is False
    db_session.commit()
    assert session.revoked_reason == "user_revoked"                 # first reason kept
    assert len(audits(db_session, "session_revoked")) == 1 and audits(db_session, "logout") == []


def test_revoke_user_sessions_keeps_current(db_session, user, create_user):
    other = create_user(email="other@example.com")
    s1, _ = login(db_session, user)
    s2, _ = login(db_session, user, now=T0 + timedelta(minutes=1))
    s3, _ = login(db_session, user, now=T0 + timedelta(minutes=2))
    o1, _ = login(db_session, other)
    n = revoke_user_sessions(db_session, user.id, "user_revoked", except_session_id=s2.id,
                             actor_id=user.id, now=T0 + DAY)
    db_session.commit()
    assert n == 2
    assert [s.id for s in list_active_sessions(db_session, user.id, now=T0 + DAY)] == [s2.id]
    assert is_session_active(db_session.get(UserSession, o1.id), now=T0 + DAY)   # other user untouched


def test_list_active_sessions_only_own_active_newest_first(db_session, user, create_user):
    other = create_user(email="other@example.com")
    a, raw_a = login(db_session, user)
    b, _ = login(db_session, user, now=T0 + timedelta(hours=1))
    c, _ = login(db_session, user, now=T0 + timedelta(hours=2))
    login(db_session, other)
    revoke_session(db_session, c, "logout", now=T0 + timedelta(hours=3))
    rotate_refresh_token(db_session, raw_a, now=T0 + timedelta(hours=4))   # a used most recently
    db_session.commit()
    assert [s.id for s in list_active_sessions(db_session, user.id, now=T0 + DAY)] == [a.id, b.id]
    assert list_active_sessions(db_session, user.id, now=T0 + 31 * DAY) == []     # all expired


def test_is_session_active(db_session, user):
    session, _ = login(db_session, user)
    assert is_session_active(session, now=T0 + DAY)
    assert not is_session_active(session, now=T0 + 30 * DAY)
    assert not is_session_active(None)
    revoke_session(db_session, session, "logout", now=T0)
    assert not is_session_active(session, now=T0 + DAY)


# =============================================================================
# Session limit (10 active sessions)
# =============================================================================

def _login_n(db, user, n, start=T0):
    return [login(db, user, now=start + i * timedelta(minutes=1))[0] for i in range(n)]


def test_tenth_session_revokes_nothing(db_session, user):
    _login_n(db_session, user, MAX_ACTIVE_SESSIONS)
    assert len(list_active_sessions(db_session, user.id, now=T0 + DAY)) == 10
    assert audits(db_session, "session_revoked") == []


def test_eleventh_session_revokes_oldest(db_session, user):
    created = _login_n(db_session, user, MAX_ACTIVE_SESSIONS)
    newest, _ = login(db_session, user, now=T0 + timedelta(hours=1))
    db_session.expire_all()
    active_ids = {s.id for s in list_active_sessions(db_session, user.id, now=T0 + DAY)}
    assert len(active_ids) == 10
    assert created[0].id not in active_ids and newest.id in active_ids
    oldest = db_session.get(UserSession, created[0].id)
    assert oldest.revoked_reason == "session_limit"
    [entry] = audits(db_session, "session_revoked")
    assert entry.details["reason"] == "session_limit" and entry.target_id == str(created[0].id)


def test_session_limit_ignores_revoked_and_expired(db_session, user):
    created = _login_n(db_session, user, MAX_ACTIVE_SESSIONS)
    revoke_session(db_session, created[3], "logout", now=T0 + timedelta(hours=1))
    db_session.commit()
    login(db_session, user, now=T0 + timedelta(hours=2))            # 9 active + 1 new = 10
    assert audits(db_session, "session_revoked") == []
    # 30 days later all earlier sessions have expired: a new login revokes nothing.
    login(db_session, user, now=T0 + 31 * DAY)
    assert audits(db_session, "session_revoked") == []


def test_session_limit_is_per_user(db_session, user, create_user):
    other = create_user(email="other@example.com")
    _login_n(db_session, user, MAX_ACTIVE_SESSIONS)
    login(db_session, other)
    assert len(list_active_sessions(db_session, user.id, now=T0 + DAY)) == 10
    assert audits(db_session, "session_revoked") == []


def test_create_session_locks_user_row_for_update(db_session, user, monkeypatch):
    """Concurrent logins are serialised on the user's row (FOR UPDATE on PostgreSQL)."""
    seen = []
    real_execute = db_session.execute

    def spy(stmt, *a, **k):
        seen.append(getattr(stmt, "_for_update_arg", None) is not None)
        return real_execute(stmt, *a, **k)

    monkeypatch.setattr(db_session, "execute", spy)
    create_session(db_session, user, now=T0)
    db_session.rollback()
    assert seen and seen[0] is True                 # the very first statement takes the lock


# =============================================================================
# Config
# =============================================================================

BASE = {"JWT_SECRET": "j" * 40, "PASSWORD_PEPPER": "p" * 40}


def test_default_lifetimes():
    s = load_settings(BASE)
    assert (s.refresh_token_days, s.session_max_days) == (7, 30)


@pytest.mark.parametrize("env", [
    {"REFRESH_TOKEN_DAYS": "0"},
    {"REFRESH_TOKEN_DAYS": "31"},
    {"REFRESH_TOKEN_DAYS": "abc"},
    {"SESSION_MAX_DAYS": "0"},
    {"SESSION_MAX_DAYS": "91"},
    {"REFRESH_TOKEN_DAYS": "10", "SESSION_MAX_DAYS": "5"},     # idle longer than absolute
])
def test_invalid_lifetimes_refused(env):
    with pytest.raises(ConfigError):
        load_settings({**BASE, **env})
