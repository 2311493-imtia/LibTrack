"""pytest configuration shared by every test module.

Loaded by pytest BEFORE any test module is imported, so the app always uses
an in-memory SQLite database during tests and can never pick up the real
Supabase DATABASE_URL or secrets from backend/.env (load_dotenv does not
override variables that are already set).

The JWT secret and pepper below are obviously fake, test-only values.
"""

import os

os.environ["TESTING"] = "1"
os.environ["DATABASE_URL"] = "sqlite:///:memory:"
os.environ["JWT_SECRET"] = "test-only-jwt-secret-not-real-0123456789abcdef"
os.environ["PASSWORD_PEPPER"] = "test-only-pepper-not-a-real-secret-0123456789"
os.environ["ACCESS_TOKEN_MINUTES"] = "15"
os.environ["PROXY_MODE"] = "none"
os.environ.pop("TRUSTED_PROXIES", None)
os.environ.pop("ADMIN_PASSWORD", None)

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from core.config import get_settings  # noqa: E402
from core.email import normalize_email  # noqa: E402
from core.security import hash_password  # noqa: E402
from database import Base, SessionLocal, engine  # noqa: E402
from main import app  # noqa: E402
from models.user import User  # noqa: E402

DEFAULT_PASSWORD = "Passw0rd-default"


@pytest.fixture()
def reset_db():
    """Fresh, empty schema for each test that touches the database."""
    Base.metadata.drop_all(bind=engine)
    Base.metadata.create_all(bind=engine)
    yield


@pytest.fixture()
def db_session(reset_db):
    session = SessionLocal()
    try:
        yield session
    finally:
        session.close()


@pytest.fixture()
def client(reset_db):
    with TestClient(app) as c:
        yield c


@pytest.fixture()
def create_user(db_session):
    """Insert a user directly (with a properly peppered Argon2id hash)."""

    def _create(
        email="user@example.com",
        name="Test User",
        password=DEFAULT_PASSWORD,
        role="user",
        is_banned=False,
    ) -> User:
        user = User(
            email=normalize_email(email),
            name=name,
            password_hash=hash_password(password),
            role=role,
            is_banned=is_banned,
        )
        db_session.add(user)
        db_session.commit()
        db_session.refresh(user)
        return user

    return _create


@pytest.fixture()
def auth_headers(client):
    """Log in through the real endpoint and return an Authorization header."""

    def _headers(email="user@example.com", password=DEFAULT_PASSWORD) -> dict:
        res = client.post("/api/auth/login", json={"email": email, "password": password})
        assert res.status_code == 200, res.text
        return {"Authorization": f"Bearer {res.json()['access_token']}"}

    return _headers


@pytest.fixture()
def set_env(monkeypatch):
    """Temporarily change settings env vars; the settings cache is reset both ways."""

    def _set(**values):
        for key, value in values.items():
            if value is None:
                monkeypatch.delenv(key, raising=False)
            else:
                monkeypatch.setenv(key, value)
        get_settings.cache_clear()

    yield _set
    monkeypatch.undo()
    get_settings.cache_clear()
