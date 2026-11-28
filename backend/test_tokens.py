"""JWT access-token tests: valid, missing, malformed, expired, tampered, alg=none,
wrong type, unknown user, lifetime limits, and RBAC rules enforced from the DB."""

import base64
import json
import os
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

import jwt
import pytest
from fastapi.testclient import TestClient

from conftest import DEFAULT_PASSWORD
from core.config import ConfigError, load_settings
from core.security import create_access_token
from models.user import User
from test_auth import admin_app

SECRET = os.environ["JWT_SECRET"]


def b64(data: dict) -> str:
    return base64.urlsafe_b64encode(json.dumps(data).encode()).rstrip(b"=").decode()


def unb64(part: str) -> dict:
    return json.loads(base64.urlsafe_b64decode(part + "=" * (-len(part) % 4)))


def bearer(token: str) -> dict:
    return {"Authorization": f"Bearer {token}"}


def claims(user_id=1, **overrides):
    now = int(datetime.now(timezone.utc).timestamp())
    base = {"sub": str(user_id), "sid": "1", "role": "user", "type": "access", "iss": "libtrack",
            "iat": now, "exp": now + 600, "jti": "x"}
    base.update(overrides)
    return base


@pytest.fixture()
def user_token(client, create_user):
    user = create_user(email="sam@example.com")
    res = client.post("/api/auth/login", json={"email": "sam@example.com", "password": DEFAULT_PASSWORD})
    return user, res.json()["access_token"]


# --- Valid / missing / malformed -------------------------------------------------

def test_valid_token_returns_me(client, user_token):
    user, token = user_token
    res = client.get("/api/users/me", headers=bearer(token))
    assert res.status_code == 200
    body = res.json()
    assert body["id"] == user.id and body["email"] == "sam@example.com"
    assert "password_hash" not in body


def test_no_token_401(client):
    res = client.get("/api/users/me")
    assert res.status_code == 401
    assert res.headers["www-authenticate"] == "Bearer"


@pytest.mark.parametrize("header", [
    "Bearer not-a-jwt",
    "Bearer a.b.c",
    "Basic dXNlcjpwYXNz",
    "Bearer ",
])
def test_malformed_token_401(client, header):
    assert client.get("/api/users/me", headers={"Authorization": header}).status_code == 401


# --- Expired / tampered / forged ---------------------------------------------------

def test_expired_token_401(client, create_user):
    user = create_user(email="sam@example.com")
    past = datetime.now(timezone.utc) - timedelta(minutes=16)
    token, _ = create_access_token(user, 1, now=past)  # expired 1 minute ago
    res = client.get("/api/users/me", headers=bearer(token))
    assert res.status_code == 401


def test_tampered_payload_401(client, user_token):
    _, token = user_token
    header, payload, signature = token.split(".")
    forged = unb64(payload)
    forged["role"] = "admin"
    tampered = f"{header}.{b64(forged)}.{signature}"   # original signature kept
    assert client.get("/api/users/me", headers=bearer(tampered)).status_code == 401
    assert TestClient(admin_app).get("/admin-only", headers=bearer(tampered)).status_code == 401


def test_tampered_sub_401(client, user_token, create_user):
    other = create_user(email="other@example.com")
    _, token = user_token
    header, payload, signature = token.split(".")
    forged = {**unb64(payload), "sub": str(other.id)}
    assert client.get("/api/users/me", headers=bearer(f"{header}.{b64(forged)}.{signature}")).status_code == 401


def test_tampered_signature_401(client, user_token):
    _, token = user_token
    header, payload, signature = token.split(".")
    bad_sig = ("A" if signature[0] != "A" else "B") + signature[1:]
    assert client.get("/api/users/me", headers=bearer(f"{header}.{payload}.{bad_sig}")).status_code == 401


def test_token_signed_with_other_secret_401(client, user_token):
    user, _ = user_token
    token = jwt.encode(claims(user.id), "a-completely-different-secret-0123456789", algorithm="HS256")
    assert client.get("/api/users/me", headers=bearer(token)).status_code == 401


def test_alg_none_token_401(client, user_token):
    user, _ = user_token
    token = f"{b64({'alg': 'none', 'typ': 'JWT'})}.{b64(claims(user.id, role='admin'))}."
    assert client.get("/api/users/me", headers=bearer(token)).status_code == 401


def test_other_algorithm_rejected(client, user_token):
    user, _ = user_token
    token = jwt.encode(claims(user.id), SECRET, algorithm="HS512")
    assert client.get("/api/users/me", headers=bearer(token)).status_code == 401


@pytest.mark.parametrize("override", [
    {"type": "refresh"},
    {"iss": "someone-else"},
])
def test_wrong_type_or_issuer_401(client, user_token, override):
    user, _ = user_token
    token = jwt.encode(claims(user.id, **override), SECRET, algorithm="HS256")
    assert client.get("/api/users/me", headers=bearer(token)).status_code == 401


@pytest.mark.parametrize("missing", ["exp", "iat", "sub", "type", "iss", "jti", "sid"])
def test_missing_required_claim_401(client, user_token, missing):
    user, _ = user_token
    payload = claims(user.id)
    payload.pop(missing)
    token = jwt.encode(payload, SECRET, algorithm="HS256")
    assert client.get("/api/users/me", headers=bearer(token)).status_code == 401


def test_token_for_unknown_user_401(client):
    token, _ = create_access_token(SimpleNamespace(id=999, role="admin"), 1)
    assert client.get("/api/users/me", headers=bearer(token)).status_code == 401


# --- Lifetime ---------------------------------------------------------------------

def test_token_lifetime_at_most_15_minutes(user_token):
    _, token = user_token
    payload = jwt.decode(token, options={"verify_signature": False})
    assert payload["exp"] - payload["iat"] <= 15 * 60


@pytest.mark.parametrize("minutes", ["60", "16", "0", "-5", "abc"])
def test_config_refuses_invalid_access_token_minutes(minutes):
    env = {"JWT_SECRET": "j" * 40, "PASSWORD_PEPPER": "p" * 40, "ACCESS_TOKEN_MINUTES": minutes}
    with pytest.raises(ConfigError):
        load_settings(env)


@pytest.mark.parametrize("env", [
    {"PASSWORD_PEPPER": "p" * 40},                               # JWT_SECRET missing
    {"JWT_SECRET": "short", "PASSWORD_PEPPER": "p" * 40},        # JWT_SECRET too short
    {"JWT_SECRET": "j" * 40},                                    # pepper missing
    {"JWT_SECRET": "j" * 40, "PASSWORD_PEPPER": "short"},        # pepper too short
])
def test_config_refuses_missing_or_short_secrets(env):
    with pytest.raises(ConfigError) as exc:
        load_settings(env)
    assert "short" not in str(exc.value).replace("too short", "")  # never echoes the value


def test_settings_repr_hides_secrets():
    s = load_settings({"JWT_SECRET": "j" * 40, "PASSWORD_PEPPER": "p" * 40})
    assert "j" * 40 not in repr(s) and "p" * 40 not in repr(s)


# --- RBAC rules (enforced from the database, not the token) ----------------------

def test_rbac_user_denied_admin_route(user_token):
    _, token = user_token
    assert TestClient(admin_app).get("/admin-only", headers=bearer(token)).status_code == 403


def test_rbac_admin_allowed_admin_route(client, create_user):
    create_user(email="boss@example.com", role="admin")
    token = client.post("/api/auth/login",
                        json={"email": "boss@example.com", "password": DEFAULT_PASSWORD}).json()["access_token"]
    res = TestClient(admin_app).get("/admin-only", headers=bearer(token))
    assert res.status_code == 200 and res.json()["ok"] is True


def test_rbac_banned_user_with_valid_token_403(client, db_session, user_token):
    user, token = user_token
    db_session.get(User, user.id).is_banned = True
    db_session.commit()
    assert client.get("/api/users/me", headers=bearer(token)).status_code == 403


def test_rbac_demoted_admin_denied_with_old_token(client, db_session, create_user):
    admin = create_user(email="boss@example.com", role="admin")
    token = client.post("/api/auth/login",
                        json={"email": "boss@example.com", "password": DEFAULT_PASSWORD}).json()["access_token"]
    assert TestClient(admin_app).get("/admin-only", headers=bearer(token)).status_code == 200

    db_session.get(User, admin.id).role = "user"   # demoted after the token was issued
    db_session.commit()
    # Token still says role=admin, but the DB role wins.
    assert TestClient(admin_app).get("/admin-only", headers=bearer(token)).status_code == 403
