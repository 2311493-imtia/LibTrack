"""pytest configuration shared by every test module (SQLite-only).

The automated suite must NEVER touch the real Supabase database. Layers:

1. Before any app import, the environment is forced to in-memory SQLite with
   TESTING=1 (database.py then does not load backend/.env at all, and refuses
   any non-SQLite URL).
2. If the app's database module was already imported before this file ran
   (e.g. by a pytest plugin), under any module name, with anything other than
   in-memory SQLite, the whole run is aborted before a single test starts.
3. Process-wide SQLAlchemy hooks refuse to connect to, or run statements on,
   any non-SQLite database. psycopg.connect is blocked as well.
4. Base.metadata.drop_all()/create_all() are wrapped so they refuse any bind
   that is not in-memory SQLite. This also covers fixtures in test_main.py.

The JWT secret and pepper below are obviously fake, test-only values.
"""

import os
import sys

import pytest

# --- Layer 2: abort if the app database module was imported too early -------
# Checks every loaded module named "database" or "*.database" (e.g. imported
# as "backend.database") that holds a SQLAlchemy engine.
def _early_database_engines():
    from sqlalchemy.engine import Engine

    for name, module in list(sys.modules.items()):
        if name == "database" or name.endswith(".database"):
            engine_obj = getattr(module, "engine", None)
            if isinstance(engine_obj, Engine):
                yield name, engine_obj


for _name, _early_engine in _early_database_engines():
    from core.db_guards import backend_name, is_sqlite_memory

    if not is_sqlite_memory(_early_engine):
        pytest.exit(
            f"SAFETY STOP: module '{_name}' was imported before conftest.py "
            f"with a '{backend_name(_early_engine)}' engine. "
            "Automated tests are SQLite-only; no test was run.",
            returncode=3,
        )

# --- Layer 1: force the test environment ----------------------------------
os.environ["TESTING"] = "1"
os.environ["DATABASE_URL"] = "sqlite:///:memory:"
os.environ["JWT_SECRET"] = "test-only-jwt-secret-not-real-0123456789abcdef"
os.environ["PASSWORD_PEPPER"] = "test-only-pepper-not-a-real-secret-0123456789"
os.environ["ACCESS_TOKEN_MINUTES"] = "15"
os.environ["PROXY_MODE"] = "none"
os.environ.pop("TRUSTED_PROXIES", None)
os.environ.pop("ADMIN_PASSWORD", None)
os.environ.pop("TEST_DATABASE_URL", None)

# --- Layer 3: refuse non-SQLite connections process-wide ------------------
from core import db_guards  # noqa: E402
from core.db_guards import UnsafeDatabaseOperation, assert_sqlite_memory  # noqa: E402

db_guards.install_sqlite_only_guards()

try:
    import psycopg  # noqa: E402

    def _blocked_psycopg_connect(*args, **kwargs):
        db_guards._block("psycopg connection", "postgresql")

    psycopg.connect = _blocked_psycopg_connect
    psycopg.Connection.connect = classmethod(lambda cls, *a, **k: _blocked_psycopg_connect())
except ImportError:  # pragma: no cover
    pass

from fastapi.testclient import TestClient  # noqa: E402

from core.config import get_settings  # noqa: E402
from core.email import normalize_email  # noqa: E402
from core.security import hash_password  # noqa: E402
from database import Base, SessionLocal, engine  # noqa: E402
from main import app  # noqa: E402
from models.user import User  # noqa: E402

if not db_guards.is_sqlite_memory(engine):  # belt and braces
    pytest.exit("SAFETY STOP: test engine is not in-memory SQLite; no test was run.", returncode=3)


# --- Layer 4: schema resets only on in-memory SQLite ------------------------
def _guard_metadata(method_name: str):
    original = getattr(Base.metadata, method_name)

    def guarded(bind=None, *args, **kwargs):
        if bind is None:
            raise UnsafeDatabaseOperation(f"{method_name}() needs an explicit SQLite bind in tests.")
        assert_sqlite_memory(bind, f"run {method_name}()")
        return original(bind=bind, *args, **kwargs)

    return guarded


Base.metadata.drop_all = _guard_metadata("drop_all")
Base.metadata.create_all = _guard_metadata("create_all")


def pytest_terminal_summary(terminalreporter):
    terminalreporter.write_line(
        f"SQLite-only guard: active={db_guards.SQLITE_ONLY_ACTIVE}, "
        f"engine=sqlite-memory={db_guards.is_sqlite_memory(engine)}, "
        f"blocked non-SQLite attempts={db_guards.BLOCKED_ATTEMPTS}"
    )


DEFAULT_PASSWORD = "Passw0rd-default"


@pytest.fixture()
def reset_db():
    """Fresh, empty schema for each test that touches the database."""
    assert_sqlite_memory(engine, "reset the test database")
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
    # https so the Secure refresh cookie is actually stored and sent back.
    with TestClient(app, base_url="https://testserver") as c:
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
