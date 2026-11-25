"""Signup and login tests, including: public signup can never create an admin."""

import pytest
from fastapi import Depends, FastAPI
from fastapi.testclient import TestClient

from conftest import DEFAULT_PASSWORD
from core.deps import require_admin
from core.security import verify_password
from models.user import User

SIGNUP = {"email": "Alice@Example.COM", "name": "Alice", "password": "Alic3-strong-pw"}

# A tiny separate app so require_admin can be tested without adding
# admin endpoints (those arrive in Phase 6).
admin_app = FastAPI()


@admin_app.get("/admin-only")
def admin_only(user: User = Depends(require_admin)):
    return {"ok": True, "admin_id": user.id}


def walk(obj):
    """Yield every key and value in nested JSON."""
    if isinstance(obj, dict):
        for k, v in obj.items():
            yield k
            yield from walk(v)
    elif isinstance(obj, list):
        for v in obj:
            yield from walk(v)
    else:
        yield obj


# --- Signup --------------------------------------------------------------------

def test_signup_creates_user_role(client, db_session):
    res = client.post("/api/auth/signup", json=SIGNUP)
    assert res.status_code == 201
    data = res.json()
    assert data["role"] == "user"
    assert data["email"] == "alice@example.com"
    assert data["is_banned"] is False
    assert data["id"] >= 1
    assert db_session.get(User, data["id"]).role == "user"


def test_signup_response_has_no_password_fields(client):
    res = client.post("/api/auth/signup", json=SIGNUP)
    items = [str(x).lower() for x in walk(res.json())]
    assert not any("password" in x or "hash" in x for x in items)
    assert SIGNUP["password"].lower() not in items
    assert not any(x.startswith("$argon2") for x in items)


def test_signup_email_stored_lowercase(client, db_session):
    client.post("/api/auth/signup", json={**SIGNUP, "email": "  MiXeD@Example.Com "})
    assert db_session.query(User).filter_by(email="mixed@example.com").count() == 1


@pytest.mark.parametrize("email", ["alice@example.com", "ALICE@EXAMPLE.COM"])
def test_signup_duplicate_email_conflict(client, email):
    assert client.post("/api/auth/signup", json=SIGNUP).status_code == 201
    res = client.post("/api/auth/signup", json={**SIGNUP, "email": email})
    assert res.status_code == 409


@pytest.mark.parametrize("password", [
    "short1",           # too short
    "lettersonly",      # no digit
    "1234567890",       # no letter
    "a1" * 65,          # too long
    "        ",         # blank
])
def test_signup_weak_password_422(client, password):
    res = client.post("/api/auth/signup", json={**SIGNUP, "password": password})
    assert res.status_code == 422


@pytest.mark.parametrize("override", [
    {"email": "not-an-email"},
    {"email": ""},
    {"name": "   "},
    {"name": ""},
])
def test_signup_invalid_fields_422(client, override):
    res = client.post("/api/auth/signup", json={**SIGNUP, **override})
    assert res.status_code == 422


def test_signup_validation_error_never_echoes_password(client):
    weak = "weakpassword"  # no digit -> 422
    res = client.post("/api/auth/signup", json={**SIGNUP, "password": weak})
    assert res.status_code == 422
    assert weak not in res.text

    # A missing field echoes the whole body as "input"; the password must not appear.
    res = client.post("/api/auth/signup", json={"email": "x@example.com", "password": "Secr3t-value"})
    assert res.status_code == 422
    assert "Secr3t-value" not in res.text


@pytest.mark.parametrize("path", ["/api/auth/signup", "/api/auth/login"])
@pytest.mark.parametrize("raw", [
    '"Secr3t-raw-1"',                                   # bare JSON string
    '["Secr3t-raw-2"]',                                 # JSON array
    '{"email": "a@example.com", "password": 12345678}',  # wrong type
    '{"email": "a@example.com", "password": "Secr3t-raw-3"',  # malformed JSON
])
def test_malformed_auth_bodies_never_echo_input(client, path, raw):
    res = client.post(path, content=raw, headers={"content-type": "application/json"})
    assert res.status_code == 422
    assert "Secr3t" not in res.text and "12345678" not in res.text
    assert all("input" not in e for e in res.json()["errors"])


def test_password_stored_as_peppered_argon2id(client, db_session):
    res = client.post("/api/auth/signup", json=SIGNUP)
    stored = db_session.get(User, res.json()["id"]).password_hash
    assert stored.startswith("$argon2id$")
    assert SIGNUP["password"] not in stored
    assert verify_password(SIGNUP["password"], stored)
    assert not verify_password(SIGNUP["password"], stored, pepper="another-pepper-" + "x" * 32)


# --- Public signup can never create an admin [C5] -----------------------------

@pytest.mark.parametrize("extra", [
    {"role": "admin"},
    {"is_admin": True},
    {"role": "user"},
    {"admin": True},
])
def test_signup_rejects_role_fields(client, db_session, extra):
    res = client.post("/api/auth/signup", json={**SIGNUP, **extra})
    assert res.status_code == 422
    assert db_session.query(User).count() == 0


def test_signup_never_overwrites_existing_admin(client, db_session, create_user):
    admin = create_user(email="boss@example.com", role="admin")
    before = (admin.password_hash, admin.role, admin.name)

    res = client.post("/api/auth/signup",
                      json={"email": "BOSS@example.com", "name": "Hacker", "password": "Hack3r-pass"})
    assert res.status_code == 409

    db_session.expire_all()
    again = db_session.get(User, admin.id)
    assert (again.password_hash, again.role, again.name) == before
    assert db_session.query(User).count() == 1


def test_signed_up_user_is_denied_admin_route(client):
    client.post("/api/auth/signup", json=SIGNUP)
    token = client.post("/api/auth/login", json={"email": SIGNUP["email"],
                                                 "password": SIGNUP["password"]}).json()["access_token"]
    res = TestClient(admin_app).get("/admin-only", headers={"Authorization": f"Bearer {token}"})
    assert res.status_code == 403


# --- Login ---------------------------------------------------------------------

def test_login_success(client, create_user):
    create_user(email="sam@example.com")
    res = client.post("/api/auth/login", json={"email": "SAM@example.com", "password": DEFAULT_PASSWORD})
    assert res.status_code == 200
    data = res.json()
    assert data["token_type"] == "bearer"
    assert 0 < data["expires_in"] <= 900
    assert data["access_token"].count(".") == 2


def test_login_wrong_password_and_unknown_email_identical(client, create_user):
    create_user(email="sam@example.com")
    wrong = client.post("/api/auth/login", json={"email": "sam@example.com", "password": "Wr0ng-password"})
    unknown = client.post("/api/auth/login", json={"email": "nobody@example.com", "password": "Wr0ng-password"})
    assert wrong.status_code == unknown.status_code == 401
    assert wrong.json() == unknown.json() == {"detail": "Invalid email or password"}


def test_login_banned_user_403(client, create_user):
    create_user(email="bad@example.com", is_banned=True)
    res = client.post("/api/auth/login", json={"email": "bad@example.com", "password": DEFAULT_PASSWORD})
    assert res.status_code == 403
    assert res.json()["detail"] == "Account is banned"


def test_login_banned_user_wrong_password_does_not_reveal_ban(client, create_user):
    create_user(email="bad@example.com", is_banned=True)
    res = client.post("/api/auth/login", json={"email": "bad@example.com", "password": "Wr0ng-password"})
    assert res.status_code == 401


def test_login_rejects_extra_fields(client, create_user):
    create_user(email="sam@example.com")
    res = client.post("/api/auth/login",
                      json={"email": "sam@example.com", "password": DEFAULT_PASSWORD, "role": "admin"})
    assert res.status_code == 422


def test_token_role_claim_matches_db_role(client, create_user):
    import jwt
    create_user(email="sam@example.com")
    token = client.post("/api/auth/login",
                        json={"email": "sam@example.com", "password": DEFAULT_PASSWORD}).json()["access_token"]
    assert jwt.decode(token, options={"verify_signature": False})["role"] == "user"
