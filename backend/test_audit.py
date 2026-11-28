"""Audit log tests: required fields, nullable actor, and no secrets ever stored."""

import json

import pytest

from conftest import DEFAULT_PASSWORD
from core.audit import AuditSecretError, log_event
from models.audit_log import AuditLog
from models.user import User

UA = "pytest-browser/1.0"


def row_text(row) -> str:
    return " ".join(repr(getattr(row, c.name)) for c in row.__table__.columns) + json.dumps(row.details)


@pytest.fixture()
def vercel_mode(set_env):
    set_env(PROXY_MODE="vercel")


def only(db, action):
    rows = db.query(AuditLog).filter_by(action=action).all()
    assert len(rows) == 1, f"expected one {action} row, found {len(rows)}"
    return rows[0]


def test_signup_and_login_success_rows(client, db_session, vercel_mode):
    headers = {"user-agent": UA, "x-vercel-forwarded-for": "203.0.113.5"}
    uid = client.post("/api/auth/signup", headers=headers,
                      json={"email": "a@example.com", "name": "A", "password": "Alic3-strong"}).json()["id"]
    client.post("/api/auth/login", headers=headers,
                json={"email": "a@example.com", "password": "Alic3-strong"})

    for action in ("signup", "login_success"):
        row = only(db_session, action)
        assert row.actor_id == uid
        assert row.target_type == "user" and row.target_id == str(uid)
        assert row.ip == "203.0.113.5"
        assert row.user_agent == UA
        assert row.created_at is not None
        assert row.details == {"email": "a@example.com"}


def test_login_failure_unknown_email_has_null_actor(client, db_session, vercel_mode):
    client.post("/api/auth/login", headers={"user-agent": UA, "x-vercel-forwarded-for": "203.0.113.6"},
                json={"email": "Ghost@Example.com", "password": "Wh4tever-pw"})
    row = only(db_session, "login_failure")
    assert row.actor_id is None
    assert row.target_type is None and row.target_id is None
    assert row.details == {"email": "ghost@example.com", "reason": "unknown_email"}
    assert row.ip == "203.0.113.6" and row.user_agent == UA


def test_login_failure_wrong_password_targets_user(client, db_session, create_user):
    user = create_user(email="sam@example.com")
    client.post("/api/auth/login", json={"email": "sam@example.com", "password": "Wr0ng-password"})
    row = only(db_session, "login_failure")
    assert row.actor_id is None
    assert row.target_type == "user" and row.target_id == str(user.id)
    assert row.details == {"email": "sam@example.com", "reason": "wrong_password"}


def test_login_failure_banned_reason(client, db_session, create_user):
    create_user(email="bad@example.com", is_banned=True)
    client.post("/api/auth/login", json={"email": "bad@example.com", "password": DEFAULT_PASSWORD})
    assert only(db_session, "login_failure").details["reason"] == "banned"


def test_spoofed_forwarded_for_ignored_in_default_mode(client, db_session):
    client.post("/api/auth/login", headers={"x-forwarded-for": "6.6.6.6"},
                json={"email": "nobody@example.com", "password": "Wh4tever-pw"})
    assert only(db_session, "login_failure").ip != "6.6.6.6"


def test_no_password_or_hash_in_any_audit_row(client, db_session, create_user):
    pw = "Sup3r-secret-pw"
    client.post("/api/auth/signup", json={"email": "a@example.com", "name": "A", "password": pw})
    client.post("/api/auth/login", json={"email": "a@example.com", "password": pw})
    client.post("/api/auth/login", json={"email": "a@example.com", "password": "Wr0ng-" + pw})
    client.post("/api/auth/login", json={"email": "ghost@example.com", "password": pw})

    hashes = [u.password_hash for u in db_session.query(User).all()]
    rows = db_session.query(AuditLog).all()
    assert len(rows) == 4
    for row in rows:
        text = row_text(row)
        assert pw not in text
        assert "$argon2" not in text
        assert all(h not in text for h in hashes)


def test_user_agent_truncated(client, db_session):
    client.post("/api/auth/login", headers={"user-agent": "x" * 2000},
                json={"email": "nobody@example.com", "password": "Wh4tever-pw"})
    assert len(only(db_session, "login_failure").user_agent) == 512


@pytest.mark.parametrize("details", [
    {"password": "x"},
    {"new_password_hash": "x"},
    {"refresh_token": "x"},
    {"jwt_secret": "x"},
    {"PASSWORD_PEPPER": "x"},
    {"outer": {"inner": {"password": "x"}}},
    {"items": [{"token": "x"}]},
    {"value": "$argon2id$v=19$m=65536,t=3,p=4$abc$def"},
])
def test_log_event_refuses_secrets(db_session, details):
    with pytest.raises(AuditSecretError):
        log_event(db_session, "test", details=details)
    assert db_session.query(AuditLog).count() == 0


def test_log_event_allows_safe_details(db_session):
    log_event(db_session, "test", details={"email": "a@example.com", "reason": "x", "via": "cli"})
    db_session.commit()
    assert db_session.query(AuditLog).count() == 1
