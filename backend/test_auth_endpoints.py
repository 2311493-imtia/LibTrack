"""Endpoint tests: login cookie, refresh rotation, logout, sid check, session
listing and revocation (in-memory SQLite only, via the guarded test client)."""

from datetime import timedelta

import pytest
from fastapi.testclient import TestClient

from conftest import DEFAULT_PASSWORD
from core.auth_cookies import REFRESH_COOKIE_NAME
from core.security import create_access_token
from core.sessions import MAX_ACTIVE_SESSIONS, hash_refresh_token
from main import app
from models.audit_log import AuditLog
from models.session import RefreshToken, UserSession
from models.user import utcnow

EMAIL = "sam@example.com"


@pytest.fixture()
def user(create_user):
    return create_user(email=EMAIL)


def do_login(client, email=EMAIL, password=DEFAULT_PASSWORD):
    res = client.post("/api/auth/login", json={"email": email, "password": password})
    assert res.status_code == 200, res.text
    return res.json()["access_token"], res.cookies.get(REFRESH_COOKIE_NAME), res


def bearer(token):
    return {"Authorization": f"Bearer {token}"}


def with_cookie(value):
    """Send exactly this refresh cookie (an explicit Cookie header wins over the jar)."""
    return {"cookie": f"{REFRESH_COOKIE_NAME}={value}"}


def set_cookie_header(res) -> str:
    return "; ".join(v for v in res.headers.get_list("set-cookie") if v.startswith(REFRESH_COOKIE_NAME))


def new_device():
    return TestClient(app, base_url="https://testserver")


# =============================================================================
# Login
# =============================================================================

def test_login_sets_secure_httponly_strict_cookie(client, user):
    _, raw, res = do_login(client)
    header = set_cookie_header(res).lower()
    assert raw and len(raw) >= 43
    assert "httponly" in header and "secure" in header
    assert "samesite=strict" in header and "path=/api/auth" in header
    assert "domain=" not in header                                  # host-only cookie
    max_age = int(header.split("max-age=")[1].split(";")[0])
    assert abs(max_age - 7 * 24 * 3600) <= 5


def test_login_body_unchanged_and_never_contains_refresh_token(client, user):
    access, raw, res = do_login(client)
    assert set(res.json()) == {"access_token", "token_type", "expires_in"}
    assert raw not in res.text
    assert res.headers["cache-control"] == "no-store"


def test_login_stores_only_token_hash(client, db_session, user):
    _, raw, _ = do_login(client)
    [token] = db_session.query(RefreshToken).all()
    assert token.token_hash == hash_refresh_token(raw)
    assert db_session.query(UserSession).count() == 1


def test_access_token_carries_sid_and_works(client, user):
    import jwt
    access, _, _ = do_login(client)
    assert jwt.decode(access, options={"verify_signature": False})["sid"]
    assert client.get("/api/users/me", headers=bearer(access)).status_code == 200


def test_failed_login_creates_no_session_or_cookie(client, db_session, user):
    res = client.post("/api/auth/login", json={"email": EMAIL, "password": "Wr0ng-password"})
    assert res.status_code == 401 and not set_cookie_header(res)
    assert db_session.query(UserSession).count() == 0


def test_login_session_limit(client, db_session, user):
    for _ in range(MAX_ACTIVE_SESSIONS + 1):
        do_login(client)
    active = db_session.query(UserSession).filter(UserSession.revoked_at.is_(None)).count()
    assert active == MAX_ACTIVE_SESSIONS
    assert db_session.query(AuditLog).filter_by(action="session_revoked").count() == 1


# =============================================================================
# Refresh
# =============================================================================

def test_refresh_rotates_cookie_and_issues_access_token(client, user):
    _, raw1, _ = do_login(client)
    res = client.post("/api/auth/refresh")
    assert res.status_code == 200
    raw2 = res.cookies.get(REFRESH_COOKIE_NAME)
    assert raw2 and raw2 != raw1 and raw2 not in res.text
    assert res.headers["cache-control"] == "no-store"
    assert client.get("/api/users/me", headers=bearer(res.json()["access_token"])).status_code == 200


def test_refresh_without_cookie_401(client, user):
    res = client.post("/api/auth/refresh")
    assert res.status_code == 401


@pytest.mark.parametrize("bad", ["", "garbage", "x" * 43, "x" * 300])
def test_refresh_with_invalid_cookie_401_and_cleared(client, user, bad):
    client.cookies.clear()
    res = client.post("/api/auth/refresh", headers=with_cookie(bad))
    assert res.status_code == 401
    assert "max-age=0" in set_cookie_header(res).lower()


def test_reused_refresh_token_revokes_session(client, db_session, user):
    access, raw1, _ = do_login(client)
    raw2 = client.post("/api/auth/refresh").cookies.get(REFRESH_COOKIE_NAME)
    client.cookies.clear()

    res = client.post("/api/auth/refresh", headers=with_cookie(raw1))      # replay old token
    assert res.status_code == 401
    assert client.post("/api/auth/refresh", headers=with_cookie(raw2)).status_code == 401
    assert client.get("/api/users/me", headers=bearer(access)).status_code == 401   # sid dead
    db_session.expire_all()
    assert db_session.query(UserSession).one().revoked_reason == "reuse_detected"
    assert db_session.query(AuditLog).filter_by(action="refresh_token_reuse").count() == 1


def test_expired_refresh_token_401(client, db_session, user):
    _, raw, _ = do_login(client)
    token = db_session.query(RefreshToken).one()
    # Move created_at back too: CHECK ck_refresh_tokens_expiry_after_creation needs expires_at > created_at.
    token.created_at = utcnow() - timedelta(days=8)
    token.expires_at = utcnow() - timedelta(seconds=1)
    db_session.commit()
    assert client.post("/api/auth/refresh").status_code == 401


def test_banned_user_refresh_403_and_session_revoked(client, db_session, user):
    do_login(client)
    db_session.get(type(user), user.id).is_banned = True
    db_session.commit()
    res = client.post("/api/auth/refresh")
    assert res.status_code == 403
    db_session.expire_all()
    assert db_session.query(UserSession).one().revoked_reason == "banned"


@pytest.mark.parametrize("origin", ["https://evil.example", "null", "https://testserver.evil.example",
                                    "ftp://testserver", "not a url"])
@pytest.mark.parametrize("path", ["/api/auth/refresh", "/api/auth/logout"])
def test_cross_origin_refresh_and_logout_refused(client, db_session, user, origin, path):
    do_login(client)
    res = client.post(path, headers={"origin": origin})
    assert res.status_code == 403
    db_session.expire_all()
    assert db_session.query(UserSession).one().revoked_at is None       # nothing happened


def test_same_origin_refresh_allowed(client, user):
    do_login(client)
    assert client.post("/api/auth/refresh", headers={"origin": "https://testserver"}).status_code == 200


# =============================================================================
# Logout
# =============================================================================

def test_logout_revokes_session_clears_cookie_and_kills_access_token(client, db_session, user):
    access, raw, _ = do_login(client)
    res = client.post("/api/auth/logout")
    assert res.status_code == 204
    header = set_cookie_header(res).lower()
    assert "max-age=0" in header and "path=/api/auth" in header
    assert client.get("/api/users/me", headers=bearer(access)).status_code == 401
    client.cookies.clear()
    assert client.post("/api/auth/refresh", headers=with_cookie(raw)).status_code == 401
    db_session.expire_all()
    assert db_session.query(UserSession).one().revoked_reason == "logout"
    [entry] = db_session.query(AuditLog).filter_by(action="logout").all()
    assert entry.actor_id == user.id


@pytest.mark.parametrize("cookie", [None, "garbage"])
def test_logout_without_valid_cookie_is_204(client, user, cookie):
    client.cookies.clear()
    res = client.post("/api/auth/logout", headers=with_cookie(cookie) if cookie else {})
    assert res.status_code == 204


def test_logout_twice_audits_once(client, db_session, user):
    _, raw, _ = do_login(client)
    client.post("/api/auth/logout")
    client.post("/api/auth/logout", headers=with_cookie(raw))
    assert db_session.query(AuditLog).filter_by(action="logout").count() == 1


# =============================================================================
# sid check
# =============================================================================

def test_access_token_for_revoked_session_401(client, db_session, user):
    access, _, _ = do_login(client)
    s = db_session.query(UserSession).one()
    s.revoked_at, s.revoked_reason = utcnow(), "admin"
    db_session.commit()
    assert client.get("/api/users/me", headers=bearer(access)).status_code == 401


def test_access_token_for_expired_session_401(client, db_session, user):
    access, _, _ = do_login(client)
    s = db_session.query(UserSession).one()
    # Move created_at back too: CHECK ck_user_sessions_expiry_after_creation needs expires_at > created_at.
    s.created_at = utcnow() - timedelta(days=31)
    s.expires_at = utcnow() - timedelta(seconds=1)
    db_session.commit()
    assert client.get("/api/users/me", headers=bearer(access)).status_code == 401


def test_access_token_with_another_users_session_401(client, db_session, user, create_user):
    other = create_user(email="other@example.com")
    with new_device() as dev:
        do_login(dev, email="other@example.com")
    other_session = db_session.query(UserSession).filter_by(user_id=other.id).one()
    forged, _ = create_access_token(user, other_session.id)        # validly signed, wrong session
    assert client.get("/api/users/me", headers=bearer(forged)).status_code == 401


def test_access_token_with_unknown_session_401(client, user):
    token, _ = create_access_token(user, 99999)
    assert client.get("/api/users/me", headers=bearer(token)).status_code == 401


# =============================================================================
# Session listing and revocation
# =============================================================================

def test_sessions_require_auth(client):
    assert client.get("/api/sessions/me").status_code == 401
    assert client.delete("/api/sessions/1").status_code == 401
    assert client.delete("/api/sessions/others").status_code == 401


def test_list_own_sessions_marks_current_and_hides_hashes(client, user):
    access, raw, _ = do_login(client)
    with new_device() as dev:
        _, raw_dev, _ = do_login(dev)
    res = client.get("/api/sessions/me", headers=bearer(access))
    assert res.status_code == 200
    items = res.json()
    assert len(items) == 2 and sum(i["current"] for i in items) == 1
    assert all("hash" not in k and "token" not in k for i in items for k in i)
    assert raw not in res.text and raw_dev not in res.text
    assert hash_refresh_token(raw) not in res.text


def test_list_excludes_other_users(client, user, create_user):
    create_user(email="other@example.com")
    access, _, _ = do_login(client)
    with new_device() as dev:
        do_login(dev, email="other@example.com")
    assert len(client.get("/api/sessions/me", headers=bearer(access)).json()) == 1


def test_revoke_own_other_session(client, db_session, user):
    access, _, _ = do_login(client)
    with new_device() as dev:
        dev_access, dev_raw, _ = do_login(dev)
        dev_session = db_session.query(UserSession).order_by(UserSession.id.desc()).first()
        res = client.delete(f"/api/sessions/{dev_session.id}", headers=bearer(access))
        assert res.status_code == 204
        assert dev.get("/api/users/me", headers=bearer(dev_access)).status_code == 401
        assert dev.post("/api/auth/refresh").status_code == 401
    assert client.get("/api/users/me", headers=bearer(access)).status_code == 200
    assert db_session.query(AuditLog).filter_by(action="session_revoked").count() == 1


def test_cannot_revoke_another_users_session(client, db_session, user, create_user):
    create_user(email="other@example.com")
    access, _, _ = do_login(client)
    with new_device() as dev:
        do_login(dev, email="other@example.com")
    other_session = db_session.query(UserSession).order_by(UserSession.id.desc()).first()
    assert client.delete(f"/api/sessions/{other_session.id}", headers=bearer(access)).status_code == 404
    db_session.expire_all()
    assert db_session.get(UserSession, other_session.id).revoked_at is None


@pytest.mark.parametrize("session_id", [99999, 0])
def test_revoke_unknown_session_404(client, user, session_id):
    access, _, _ = do_login(client)
    assert client.delete(f"/api/sessions/{session_id}", headers=bearer(access)).status_code == 404


def test_revoke_current_session_logs_out(client, db_session, user):
    access, _, _ = do_login(client)
    current = db_session.query(UserSession).one()
    res = client.delete(f"/api/sessions/{current.id}", headers=bearer(access))
    assert res.status_code == 204 and "max-age=0" in set_cookie_header(res).lower()
    assert client.get("/api/users/me", headers=bearer(access)).status_code == 401


def test_revoke_others_keeps_current(client, db_session, user):
    access, _, _ = do_login(client)
    for _ in range(3):
        with new_device() as dev:
            do_login(dev)
    res = client.delete("/api/sessions/others", headers=bearer(access))
    assert res.status_code == 200 and res.json() == {"revoked": 3}
    assert len(client.get("/api/sessions/me", headers=bearer(access)).json()) == 1
    assert client.get("/api/users/me", headers=bearer(access)).status_code == 200


def test_no_raw_refresh_token_anywhere_in_audit(client, db_session, user):
    _, raw1, _ = do_login(client)
    raw2 = client.post("/api/auth/refresh").cookies.get(REFRESH_COOKIE_NAME)
    client.post("/api/auth/logout")
    dump = " ".join(repr((a.details, a.user_agent, a.ip)) for a in db_session.query(AuditLog).all())
    for raw in (raw1, raw2):
        assert raw not in dump and hash_refresh_token(raw) not in dump
