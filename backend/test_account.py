"""Own-account features: profile update, password change, login rate limiting."""

import pytest

from conftest import DEFAULT_PASSWORD
from core.rate_limit import MAX_FAILURES_PER_EMAIL
from models.audit_log import AuditLog
from models.user import User

NEW_PASSWORD = "N3w-strong-password"


@pytest.fixture()
def me(create_user):
    return create_user(email="sam@example.com", name="Sam")


def login(client, email="sam@example.com", password=DEFAULT_PASSWORD):
    return client.post("/api/auth/login", json={"email": email, "password": password})


def bearer(res):
    return {"Authorization": f"Bearer {res.json()['access_token']}"}


# --- Profile -------------------------------------------------------------------

def test_update_profile(client, db_session, me):
    h = bearer(login(client))
    res = client.patch("/api/users/me", json={"name": " Samuel ", "email": "SAMUEL@Example.com"}, headers=h)
    assert res.status_code == 200 and res.json()["name"] == "Samuel" and res.json()["email"] == "samuel@example.com"
    assert db_session.query(AuditLog).filter_by(action="profile_updated").count() == 1


@pytest.mark.parametrize("payload", [{"role": "admin"}, {"is_banned": False}, {"name": "  "}, {"email": "nope"}])
def test_profile_rejects_invalid_or_privileged_fields(client, me, payload):
    assert client.patch("/api/users/me", json=payload, headers=bearer(login(client))).status_code == 422


def test_profile_email_must_be_unique(client, me, create_user):
    create_user(email="taken@example.com")
    res = client.patch("/api/users/me", json={"email": "taken@example.com"}, headers=bearer(login(client)))
    assert res.status_code == 409


# --- Password change -------------------------------------------------------------

def test_change_password_revokes_other_sessions(client, db_session, me):
    other = bearer(login(client))                       # e.g. another device
    current = bearer(login(client))
    res = client.post("/api/users/me/password", headers=current,
                      json={"current_password": DEFAULT_PASSWORD, "new_password": NEW_PASSWORD})
    assert res.status_code == 204
    assert client.get("/api/users/me", headers=current).status_code == 200
    assert client.get("/api/users/me", headers=other).status_code == 401
    assert login(client).status_code == 401
    assert login(client, password=NEW_PASSWORD).status_code == 200
    assert db_session.query(AuditLog).filter_by(action="password_changed").count() == 1


def test_change_password_wrong_current(client, me):
    res = client.post("/api/users/me/password", headers=bearer(login(client)),
                      json={"current_password": "Wr0ng-password", "new_password": NEW_PASSWORD})
    assert res.status_code == 400


@pytest.mark.parametrize("new", ["short1", "lettersonly", DEFAULT_PASSWORD])
def test_change_password_rejects_weak_or_same(client, me, new):
    res = client.post("/api/users/me/password", headers=bearer(login(client)),
                      json={"current_password": DEFAULT_PASSWORD, "new_password": new})
    assert res.status_code == 422
    assert new not in res.text


# --- Login rate limiting -----------------------------------------------------------

def test_login_locked_after_repeated_failures(client, me):
    for _ in range(MAX_FAILURES_PER_EMAIL):
        assert login(client, password="Wr0ng-password").status_code == 401
    res = login(client)                                  # even the right password is refused now
    assert res.status_code == 429 and "Retry-After" in res.headers


def test_unknown_email_is_limited_the_same_way(client):
    for _ in range(MAX_FAILURES_PER_EMAIL):
        login(client, email="ghost@example.com", password="Wr0ng-password")
    assert login(client, email="ghost@example.com", password="Wr0ng-password").status_code == 429


def test_success_resets_the_email_counter(client, me):
    for _ in range(MAX_FAILURES_PER_EMAIL - 1):
        login(client, password="Wr0ng-password")
    assert login(client).status_code == 200
    assert login(client, password="Wr0ng-password").status_code == 401     # counting starts again


def test_rate_limited_attempts_are_audited(client, db_session, me):
    for _ in range(MAX_FAILURES_PER_EMAIL + 1):
        login(client, password="Wr0ng-password")
    assert db_session.query(AuditLog).filter_by(action="login_rate_limited").count() == 1


def test_banned_user_rejected_everywhere(client, db_session, me):
    h = bearer(login(client))
    db_session.get(User, me.id).is_banned = True
    db_session.commit()
    assert client.get("/api/users/me", headers=h).status_code == 403
    assert client.get("/api/books", headers=h).status_code == 403
    assert login(client).status_code == 403
