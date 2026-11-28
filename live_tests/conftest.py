"""Opt-in live smoke tests against the existing Supabase database.

NOTHING here runs unless BOTH are given:
    LIBTRACK_LIVE_TESTS=1  and  pytest live_tests --live

Safety design
-------------
* Connection string comes ONLY from TEST_DATABASE_URL (environment, or the
  TEST_DATABASE_URL key of backend/.env). DATABASE_URL is never used and no
  other .env value is loaded into this process.
* No schema changes: Base.metadata.create_all()/drop_all() raise
  unconditionally, and a statement guard rejects CREATE/DROP/ALTER/TRUNCATE/...
  and DELETE/UPDATE without WHERE *before* they reach the server. (This guard
  is defence in depth; the real protection is the rolled-back transaction.)
* Every test runs inside ONE outer transaction that is always rolled back.
  The app's sessions join it as savepoints, so the app's own commit() calls
  only release a savepoint; nothing is ever committed to Supabase. Other
  connections (including production) never see test rows.
* SET LOCAL statement_timeout / lock_timeout keep tests from holding locks.
* Pre-flight checks (read-only) skip tests whose tables/migration are missing;
  tests never migrate.
* Test rows carry this run's token in a fixed format (core.db_guards:
  make_test_isbn / make_test_email). After rollback, a separate connection
  checks every registered row; if one somehow exists, ONLY that exact row
  (matching id AND marker AND this run's format, exactly one row) is
  deleted, and the test fails loudly.
* Existing books are verified unchanged (row count + checksum) after each test.
* The app's own engine also points at the test database but is blocked from
  executing anything, so every query must go through the rolled-back connection.
* Connection problems are reported by exception type only, never the URL,
  host or credentials; the URL is never kept in a fixture's local variables.
"""

import os
import sys
from pathlib import Path

import pytest

LIVE_DIR = Path(__file__).resolve().parent
BACKEND = LIVE_DIR.parent / "backend"
if str(BACKEND) not in sys.path:
    sys.path.insert(0, str(BACKEND))

from core import db_guards  # noqa: E402  (imports SQLAlchemy only, no app/database code)

RUN_TOKEN = db_guards.new_run_token()      # one per pytest session, e.g. "7f3a9c21"
LIVE_STATEMENT_TIMEOUT = "5s"
LIVE_LOCK_TIMEOUT = "2s"


def pytest_addoption(parser):
    parser.addoption("--live", action="store_true", default=False,
                     help="Run live smoke tests against Supabase (also needs LIBTRACK_LIVE_TESTS=1).")


def pytest_collection_modifyitems(config, items):
    if db_guards.live_tests_enabled(config.getoption("--live"), os.environ):
        return
    skip = pytest.mark.skip(reason="live Supabase tests need --live and LIBTRACK_LIVE_TESTS=1")
    for item in items:
        if LIVE_DIR in Path(str(item.path)).resolve().parents:  # only our own tests
            item.add_marker(skip)


# ---------------------------------------------------------------------------
# Helpers that never expose the connection string
# ---------------------------------------------------------------------------
def _app_database_already_imported() -> bool:
    return any(
        name == "database" or name.endswith(".database")
        for name, mod in list(sys.modules.items())
        if isinstance(getattr(mod, "engine", None), db_guards.Engine)
    )


def _test_database_url():
    """TEST_DATABASE_URL from the environment or backend/.env (only this key)."""
    value = os.environ.get("TEST_DATABASE_URL")
    if not value:
        from dotenv import dotenv_values

        value = dotenv_values(BACKEND / ".env").get("TEST_DATABASE_URL")
    if value and value.startswith("postgresql://"):
        value = "postgresql+psycopg://" + value[len("postgresql://"):]
    return value or None


def _build_live_engine():
    """Create the guarded live engine, or skip/fail without revealing the URL."""
    from sqlalchemy import create_engine
    from sqlalchemy.pool import NullPool

    if _test_database_url() is None:
        pytest.skip("TEST_DATABASE_URL is not set")
    try:
        eng = create_engine(_test_database_url(), poolclass=NullPool,
                            connect_args={"prepare_threshold": None, "connect_timeout": 10})
    except Exception as exc:
        pytest.fail(f"Invalid TEST_DATABASE_URL ({type(exc).__name__})", pytrace=False)
    db_guards.install_statement_guard(eng)
    return eng


def _connect(engine):
    """engine.connect() that reports failures by exception type only."""
    try:
        return engine.connect()
    except Exception as exc:
        pytest.fail(f"Cannot connect to TEST_DATABASE_URL ({type(exc).__name__})", pytrace=False)


# ---------------------------------------------------------------------------
# Session setup (only reached when live tests are enabled)
# ---------------------------------------------------------------------------
@pytest.fixture(scope="session")
def run_token():
    return RUN_TOKEN


@pytest.fixture(scope="session")
def live_app():
    """Import the app pointed at the Supabase test database, with test-only secrets.

    The app's own engine is blocked from executing anything below; every query
    goes through live_session (one transaction that is always rolled back).
    """
    if db_guards.SQLITE_ONLY_ACTIVE or _app_database_already_imported():
        pytest.skip("live tests must run in their own pytest session: pytest live_tests --live")

    url = _test_database_url()
    if url is None:
        pytest.skip("TEST_DATABASE_URL is not set")
    os.environ.pop("TESTING", None)
    os.environ["DATABASE_URL"] = url
    # Test-only secrets: test users exist only inside the rolled-back transaction.
    os.environ["JWT_SECRET"] = "live-test-only-jwt-secret-not-real-0123456789"
    os.environ["PASSWORD_PEPPER"] = "live-test-only-pepper-not-real-0123456789ab"

    from sqlalchemy import event

    import database
    from main import app

    # Real schema changes are never allowed from live tests.
    def _refuse(*args, **kwargs):
        raise db_guards.UnsafeDatabaseOperation("create_all/drop_all are forbidden in live tests.")

    database.Base.metadata.create_all = _refuse
    database.Base.metadata.drop_all = _refuse

    # The app's own engine must never be used; everything goes through live_session.
    def _app_engine_used(*args, **kwargs):
        raise db_guards.UnsafeDatabaseOperation("App engine used directly in a live test.")

    event.listen(database.engine, "before_cursor_execute", _app_engine_used)
    return app, database


@pytest.fixture(scope="session")
def live_engine(live_app):
    eng = _build_live_engine()
    with _connect(eng) as conn:
        conn.exec_driver_sql("SELECT 1")
    yield eng
    eng.dispose()


@pytest.fixture(scope="session")
def live_schema(live_engine):
    """Read-only snapshot: existing tables and Alembic revision."""
    with _connect(live_engine) as conn:
        trans = conn.begin()
        conn.exec_driver_sql("SET TRANSACTION READ ONLY")
        tables = {r[0] for r in conn.exec_driver_sql(
            "select table_name from information_schema.tables where table_schema = 'public'")}
        revision = None
        if "alembic_version" in tables:
            revision = conn.exec_driver_sql("select version_num from alembic_version").scalar()
        trans.rollback()
    return {"tables": tables, "revision": revision}


@pytest.fixture()
def require_tables(live_schema):
    def _require(*tables, revision=None):
        missing = [t for t in tables if t not in live_schema["tables"]]
        if missing:
            pytest.skip(f"Supabase is missing tables {missing}; tests never migrate")
        if revision is not None and live_schema["revision"] != revision:
            pytest.skip(f"Supabase is at migration {live_schema['revision']!r}, test needs {revision!r}")
    return _require


def _books_fingerprint(conn):
    return conn.exec_driver_sql(
        "select count(*), coalesce(md5(string_agg(b::text, ',' order by b.id)), '') from books b"
    ).one()


# ---------------------------------------------------------------------------
# Per-test rolled-back transaction
# ---------------------------------------------------------------------------
@pytest.fixture()
def created():
    """Registry of rows a test created: list of (table, id, marker_value)."""
    return []


@pytest.fixture()
def live_session(live_engine, live_schema, created, run_token):
    from sqlalchemy.orm import Session

    has_books = "books" in live_schema["tables"]
    with _connect(live_engine) as fp_conn:      # existing books, before the test
        fp_trans = fp_conn.begin()
        fp_conn.exec_driver_sql("SET TRANSACTION READ ONLY")
        before = _books_fingerprint(fp_conn) if has_books else None
        fp_trans.rollback()

    conn = _connect(live_engine)
    outer = conn.begin()
    conn.exec_driver_sql(f"SET LOCAL statement_timeout = '{LIVE_STATEMENT_TIMEOUT}'")
    conn.exec_driver_sql(f"SET LOCAL lock_timeout = '{LIVE_LOCK_TIMEOUT}'")
    session = Session(bind=conn, join_transaction_mode="create_savepoint")
    try:
        yield session
    finally:
        session.close()
        outer.rollback()                        # nothing is ever committed
        conn.close()
        _verify_and_cleanup(live_engine, created, run_token, before)


def _verify_and_cleanup(live_engine, created, token, before):
    with _connect(live_engine) as conn:
        trans = conn.begin()
        try:
            leaked = db_guards.cleanup_leaked_rows(conn, created, token)
            after = _books_fingerprint(conn) if before is not None else None
        except Exception:
            trans.rollback()
            raise
        if leaked:
            trans.commit()                      # only the exact leaked test rows
        else:
            trans.rollback()
    if leaked:
        pytest.fail(f"Test rows were committed and have been removed: {leaked}", pytrace=False)
    if before is not None and after != before:
        pytest.fail("Existing books changed during a live test (count/checksum differ). "
                    "Check for concurrent production writes.", pytrace=False)


LIVE_AUTH_TABLES = ("books", "users", "user_sessions", "refresh_tokens", "audit_logs")
LIVE_TEST_PASSWORD = "Live-test-pw-123"


@pytest.fixture()
def live_client(live_app, live_session, live_schema, created, run_token):
    """Test client signed in as a run-marked test user.

    Book routes need a signed-in user. The user, its session and every other
    row exist only inside the rolled-back transaction; the user is also
    registered for the exact-row emergency cleanup.
    """
    from fastapi.testclient import TestClient

    missing = [t for t in LIVE_AUTH_TABLES if t not in live_schema["tables"]]
    if missing:
        pytest.skip(f"Supabase is missing tables {missing}; tests never migrate")

    app, database = live_app

    def _get_db():
        yield live_session

    app.dependency_overrides[database.get_db] = _get_db
    try:
        with TestClient(app, base_url="https://testserver") as client:
            email = db_guards.make_test_email(run_token, 1)
            res = client.post("/api/auth/signup",
                              json={"email": email, "name": "Live Test", "password": LIVE_TEST_PASSWORD})
            assert res.status_code == 201, res.text
            created.append(("users", res.json()["id"], email))
            res = client.post("/api/auth/login", json={"email": email, "password": LIVE_TEST_PASSWORD})
            assert res.status_code == 200, res.text
            client.headers["Authorization"] = f"Bearer {res.json()['access_token']}"
            yield client
    finally:
        app.dependency_overrides.pop(database.get_db, None)


@pytest.fixture()
def test_isbn(run_token):
    """New 13-character ISBN in this run's marker format on each call."""
    counter = iter(range(1, 10000))
    return lambda: db_guards.make_test_isbn(run_token, next(counter))


@pytest.fixture()
def test_title(run_token):
    return f"Live test lt{run_token}"
