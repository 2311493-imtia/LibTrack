"""Tests for the database safety guards (core/db_guards.py, conftest.py, database.py).

Every "dangerous" target here is a FAKE Postgres URL on 127.0.0.1 port 1,
where nothing listens, so even if a guard failed nothing real could be reached.
"""

import os
import re
import subprocess
import sys
import textwrap
from pathlib import Path

import pytest
from sqlalchemy import create_engine, inspect, text
from sqlalchemy.pool import NullPool

from core import db_guards
from core.db_guards import (
    UnsafeDatabaseOperation,
    assert_sqlite_memory,
    check_live_statement,
    cleanup_leaked_rows,
    install_statement_guard,
    is_sqlite_memory,
    is_test_email,
    is_test_isbn,
    live_tests_enabled,
    make_test_email,
    make_test_isbn,
    new_run_token,
)
from database import Base, engine

BACKEND = Path(__file__).resolve().parent
FAKE_PG = "postgresql+psycopg://guard:guardpw@127.0.0.1:1/guard_db"

# Matches any "scheme://user:password@" credential section in text.
_CREDENTIALS_IN_URL = re.compile(r"([a-z][a-z0-9+.\-]*://)[^\s/@'\"]*@", re.IGNORECASE)


def safe(text: str) -> str:
    """Redact connection-string credentials before text can appear in test output."""
    return _CREDENTIALS_IN_URL.sub(r"\1[redacted]@", text or "")


def run_isolated(code: str, env: dict) -> subprocess.CompletedProcess:
    """Run Python in a subprocess; its stdout/stderr are redacted before use."""
    res = subprocess.run([sys.executable, "-I", "-c", code], cwd=BACKEND, env=env,
                         capture_output=True, text=True, timeout=60)
    res.stdout, res.stderr = safe(res.stdout), safe(res.stderr)
    return res


# Subprocess snippet: import database.py and print ONLY the backend type and
# database name, never the URL. Any exception is reduced to its type and a
# message that has passed through the same redaction.
_IMPORT_DATABASE = textwrap.dedent(r"""
    import re, sys
    sys.path.insert(0, '.')
    try:
        import database
    except Exception as exc:
        msg = re.sub(r"([a-z][a-z0-9+.\-]*://)[^\s/@'\"]*@", r"\1[redacted]@", str(exc), flags=re.I)
        print(f"IMPORT-ERROR {type(exc).__name__}: {msg}", file=sys.stderr)
        sys.exit(1)
    print(database.engine.dialect.name, database.engine.url.database)
""")


@pytest.fixture(autouse=True)
def keep_blocked_counter():
    """Tests here trigger the guards on purpose; don't count those in the summary."""
    before = db_guards.BLOCKED_ATTEMPTS
    yield
    db_guards.BLOCKED_ATTEMPTS = before


@pytest.fixture()
def fake_pg_engine():
    eng = create_engine(FAKE_PG, poolclass=NullPool)
    yield eng
    eng.dispose()


# =============================================================================
# SQLite-only mode
# =============================================================================

def test_suite_engine_is_in_memory_sqlite():
    assert is_sqlite_memory(engine)
    assert db_guards.SQLITE_ONLY_ACTIVE


@pytest.mark.parametrize("url, ok", [
    ("sqlite:///:memory:", True),
    ("sqlite://", True),
    ("sqlite:///some-file.db", False),
    (FAKE_PG, False),
    ("postgresql://u:p@db.example.com:5432/postgres", False),
])
def test_is_sqlite_memory(url, ok):
    assert is_sqlite_memory(url) is ok


def test_assert_sqlite_memory_message_hides_url(fake_pg_engine):
    with pytest.raises(UnsafeDatabaseOperation) as exc:
        assert_sqlite_memory(fake_pg_engine, "reset")
    msg = str(exc.value)
    assert "postgresql" in msg
    assert "guardpw" not in msg and "127.0.0.1" not in msg and "guard_db" not in msg


def test_non_sqlite_connection_blocked_before_network(fake_pg_engine):
    # If the guard did not fire we would get an OperationalError from psycopg instead.
    with pytest.raises(UnsafeDatabaseOperation):
        fake_pg_engine.connect()
    assert db_guards.BLOCKED_ATTEMPTS >= 1


def test_direct_psycopg_connect_blocked():
    import psycopg
    with pytest.raises(UnsafeDatabaseOperation):
        psycopg.connect("postgresql://guard:guardpw@127.0.0.1:1/guard_db")


@pytest.mark.parametrize("method", ["drop_all", "create_all"])
def test_metadata_reset_refused_on_non_sqlite(fake_pg_engine, method):
    with pytest.raises(UnsafeDatabaseOperation):
        getattr(Base.metadata, method)(bind=fake_pg_engine)


@pytest.mark.parametrize("method", ["drop_all", "create_all"])
def test_metadata_reset_refused_on_file_sqlite(tmp_path, method):
    file_engine = create_engine(f"sqlite:///{tmp_path / 'x.db'}")
    with pytest.raises(UnsafeDatabaseOperation):
        getattr(Base.metadata, method)(bind=file_engine)
    file_engine.dispose()


def test_metadata_reset_needs_explicit_bind():
    with pytest.raises(UnsafeDatabaseOperation):
        Base.metadata.drop_all()


def test_metadata_reset_allowed_on_memory_sqlite(reset_db):
    assert "books" in inspect(engine).get_table_names()


def _clean_env(**overrides):
    env = {k: v for k, v in os.environ.items() if k not in ("TESTING", "DATABASE_URL")}
    env.update(overrides)
    return env


def test_safe_redacts_credentials():
    text = f"failed: {FAKE_PG} and postgresql://postgres:s3cret@db.example.com:5432/postgres"
    out = safe(text)
    assert "guardpw" not in out and "s3cret" not in out and "guard:" not in out
    assert "postgresql+psycopg://[redacted]@127.0.0.1:1/guard_db" in out


def test_database_module_refuses_non_sqlite_when_testing():
    """database.py itself refuses a non-SQLite URL when TESTING=1."""
    res = run_isolated(_IMPORT_DATABASE, _clean_env(TESTING="1", DATABASE_URL=FAKE_PG))
    assert res.returncode != 0
    assert "TESTING=1 requires a SQLite DATABASE_URL" in res.stderr, res.stderr
    assert "guardpw" not in res.stderr and "127.0.0.1" not in res.stderr


def test_database_module_does_not_load_dotenv_when_testing():
    """With TESTING=1 and no DATABASE_URL, .env must not be read: in-memory SQLite is used.

    Only the backend type and database name are printed, so even if this guard
    ever broke and the real .env were loaded, no URL or password could appear.
    """
    res = run_isolated(_IMPORT_DATABASE, _clean_env(TESTING="1"))
    assert res.returncode == 0, res.stderr
    assert res.stdout.split() == ["sqlite", ":memory:"], res.stdout


@pytest.mark.parametrize("module_name", ["database", "backend.database", "app.database"])
def test_conftest_aborts_when_database_imported_early(tmp_path, module_name):
    """Reproduces the incident: a plugin imports the app's database module
    before conftest.py, possibly under a package-qualified name. The run must
    stop before any test executes.

    The plugin installs a stand-in module whose engine points at the fake
    Postgres URL; the real database.py (and backend/.env) is never loaded.
    """
    (tmp_path / "early_import_plugin.py").write_text(textwrap.dedent(f"""
        import sys, types
        from sqlalchemy import create_engine
        from sqlalchemy.pool import NullPool
        fake = types.ModuleType({module_name!r})
        fake.engine = create_engine({FAKE_PG!r}, poolclass=NullPool)
        sys.modules[{module_name!r}] = fake
    """))
    env = _clean_env(PYTHONPATH=f"{tmp_path}{os.pathsep}{BACKEND}")
    res = subprocess.run(
        [sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider",
         "-p", "early_import_plugin", str(BACKEND / "test_docs.py")],
        cwd=BACKEND, env=env, capture_output=True, text=True, timeout=120,
    )
    output = safe(res.stdout + res.stderr)
    assert res.returncode in (3, 4), output         # 4 = stopped while loading conftest.py
    assert "SAFETY STOP" in output and module_name in output
    assert "passed" not in output                   # no test ran
    assert "guardpw" not in res.stdout + res.stderr and "127.0.0.1" not in res.stdout + res.stderr


def test_conftest_ignores_unrelated_modules_named_database(tmp_path):
    """A third-party '*.database' module without a SQLAlchemy engine must not stop the run."""
    (tmp_path / "unrelated_plugin.py").write_text(textwrap.dedent("""
        import sys, types
        mod = types.ModuleType("somelib.database")
        mod.engine = "not an engine"
        sys.modules["somelib.database"] = mod
    """))
    env = _clean_env(PYTHONPATH=f"{tmp_path}{os.pathsep}{BACKEND}")
    res = subprocess.run(
        [sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider",
         "-p", "unrelated_plugin", str(BACKEND / "test_docs.py")],
        cwd=BACKEND, env=env, capture_output=True, text=True, timeout=120,
    )
    output = safe(res.stdout + res.stderr)
    assert res.returncode == 0, output
    assert "3 passed" in output


# =============================================================================
# Live mode statement guard
# =============================================================================

@pytest.mark.parametrize("sql", [
    "DROP TABLE books",
    "drop table if exists books",
    "  CREATE TABLE x (id int)",
    "ALTER TABLE books ADD COLUMN x int",
    "TRUNCATE books",
    "truncate table books restart identity",
    "GRANT ALL ON books TO public",
    "REVOKE ALL ON books FROM public",
    "COMMENT ON TABLE books IS 'x'",
    "VACUUM books",
    "CREATE INDEX ix ON books (title)",
    "DO $$ BEGIN DELETE FROM books; END $$",
    "SELECT 1; DROP TABLE books",
    "/* hide */ DROP TABLE books",
    "-- hide\nDROP TABLE books",
    "(DROP TABLE books)",
    "DELETE FROM books",
    "delete from books   ",
    "UPDATE books SET title = 'x'",
    "WITH d AS (DELETE FROM books RETURNING id) SELECT * FROM d",
    "LOCK TABLE books",
    "COPY books TO STDOUT",
])
def test_live_guard_blocks(sql):
    with pytest.raises(UnsafeDatabaseOperation):
        check_live_statement(sql)


@pytest.mark.parametrize("sql", [
    "SELECT * FROM books",
    "select count(*) from books where id = 1",
    "INSERT INTO books (title) VALUES ('x') RETURNING id",
    "UPDATE books SET title = 'x' WHERE id = 5",
    "DELETE FROM books WHERE id = 5 AND isbn = 'Tabc'",
    "SET LOCAL statement_timeout = '5s'",
    "SET TRANSACTION READ ONLY",
    "SAVEPOINT sa_savepoint_1",
    "RELEASE SAVEPOINT sa_savepoint_1",
    "ROLLBACK TO SAVEPOINT sa_savepoint_1",
])
def test_live_guard_allows(sql):
    check_live_statement(sql)


def test_install_statement_guard_stops_ddl_before_execution(tmp_path):
    eng = create_engine(f"sqlite:///{tmp_path / 'guarded.db'}")
    with eng.begin() as conn:                         # set up before installing the guard
        conn.execute(text("CREATE TABLE books (id INTEGER PRIMARY KEY, title TEXT)"))
        conn.execute(text("INSERT INTO books (title) VALUES ('keep me')"))
    install_statement_guard(eng)

    with eng.connect() as conn:
        with pytest.raises(UnsafeDatabaseOperation):
            conn.execute(text("DROP TABLE books"))
        with pytest.raises(UnsafeDatabaseOperation):
            conn.execute(text("DELETE FROM books"))
        assert conn.execute(text("SELECT title FROM books")).scalar() == "keep me"
    eng.dispose()


# =============================================================================
# Live opt-in gate
# =============================================================================

@pytest.mark.parametrize("flag, env, expected", [
    (False, {}, False),
    (True, {}, False),                                # flag alone is not enough
    (False, {"LIBTRACK_LIVE_TESTS": "1"}, False),     # env alone is not enough
    (True, {"LIBTRACK_LIVE_TESTS": "0"}, False),
    (True, {"LIBTRACK_LIVE_TESTS": "yes"}, False),
    (True, {"LIBTRACK_LIVE_TESTS": "1"}, True),
])
def test_live_tests_enabled(flag, env, expected):
    assert live_tests_enabled(flag, env) is expected


# =============================================================================
# Live-test markers (I1)
# =============================================================================

def test_run_token_format():
    token = new_run_token()
    assert re.fullmatch(r"[0-9a-f]{8}", token)
    assert new_run_token() != token


def test_make_test_isbn_matches_its_own_run_only():
    token, other = "7f3a9c21", "00000000"
    isbn = make_test_isbn(token, 1)
    assert isbn == "T7f3a9c210001" and len(isbn) == 13      # fits books.isbn VARCHAR(13)
    assert is_test_isbn(isbn, token)
    assert not is_test_isbn(isbn, other)                      # another run's marker


@pytest.mark.parametrize("value", [
    "9780743273563",          # a real ISBN
    "T7f3a9c21000",           # too short
    "T7f3a9c2100011",         # too long
    "t7f3a9c210001",          # wrong case
    "XT7f3a9c210001",         # prefix
    "T7f3a9c21000a",          # non-digit counter
    "", None, 12345,
])
def test_is_test_isbn_rejects_non_markers(value):
    assert not is_test_isbn(value, "7f3a9c21")


def test_make_test_email_matches_its_own_run_only():
    token = "7f3a9c21"
    email = make_test_email(token, 3)
    assert email == "libtrack-test+lt7f3a9c21-3@example.com"
    assert is_test_email(email, token)
    assert not is_test_email(email, "00000000")
    assert not is_test_email("someone@example.com", token)
    assert not is_test_email("x" + email, token)


@pytest.mark.parametrize("token", ["", "7F3A9C21", "7f3a9c2", "7f3a9c21a", ".*", "7f3a9c2|"])
def test_invalid_run_token_rejected(token):
    with pytest.raises(ValueError):
        make_test_isbn(token, 1)
    with pytest.raises(ValueError):
        is_test_isbn("T" + "0" * 12, token)


@pytest.mark.parametrize("n", [0, 10000, -1])
def test_isbn_counter_range(n):
    with pytest.raises(ValueError):
        make_test_isbn("7f3a9c21", n)


# =============================================================================
# Emergency cleanup (I1): only the exact leaked rows of THIS run
# =============================================================================

TOKEN = "7f3a9c21"


@pytest.fixture()
def cleanup_db(tmp_path):
    """File SQLite DB with a books table shaped like the real one, plus real rows."""
    eng = create_engine(f"sqlite:///{tmp_path / 'cleanup.db'}")
    with eng.begin() as conn:
        conn.execute(text("CREATE TABLE books (id INTEGER PRIMARY KEY, title TEXT, isbn VARCHAR(13) UNIQUE)"))
        conn.execute(text("CREATE TABLE users (id INTEGER PRIMARY KEY, email VARCHAR(254) UNIQUE)"))
        conn.execute(text("INSERT INTO books (id, title, isbn) VALUES "
                          "(8, 'Real book', '9780743273563'), "
                          "(20, 'Leaked test book', :leaked), "
                          "(21, 'Other run test book', :other_run)"),
                     {"leaked": make_test_isbn(TOKEN, 1), "other_run": make_test_isbn("00000000", 1)})
        conn.execute(text("INSERT INTO users (id, email) VALUES (1, 'real@example.com'), (2, :e)"),
                     {"e": make_test_email(TOKEN, 1)})
    yield eng
    eng.dispose()


def rows(eng, table):
    with eng.connect() as conn:
        return {tuple(r) for r in conn.execute(text(f"SELECT id, {'isbn' if table == 'books' else 'email'} FROM {table}"))}


def test_cleanup_deletes_only_exact_leaked_rows(cleanup_db):
    created = [("books", 20, make_test_isbn(TOKEN, 1)), ("users", 2, make_test_email(TOKEN, 1))]
    with cleanup_db.begin() as conn:
        leaked = cleanup_leaked_rows(conn, created, TOKEN)
    assert leaked == [("books", 20), ("users", 2)]
    assert rows(cleanup_db, "books") == {(8, "9780743273563"), (21, make_test_isbn("00000000", 1))}
    assert rows(cleanup_db, "users") == {(1, "real@example.com")}


@pytest.mark.parametrize("entry", [
    ("books", 8, "9780743273563"),                  # real book: marker is not a test marker
    ("books", 8, make_test_isbn(TOKEN, 1)),         # real book id + our marker: id/marker mismatch
    ("books", 20, make_test_isbn(TOKEN, 2)),        # right id, wrong counter
    ("books", 21, make_test_isbn("00000000", 1)),   # another run's row
    ("books", "20", make_test_isbn(TOKEN, 1)),      # id must be a real int
    ("books", True, make_test_isbn(TOKEN, 1)),      # bool is not an id
    ("books", 20, None),
    ("users", 1, "real@example.com"),               # real user
    ("audit_logs", 1, make_test_isbn(TOKEN, 1)),    # table not allowed
    ("books; DROP TABLE books", 20, make_test_isbn(TOKEN, 1)),
    ("books", 20),                                   # malformed entry
    "garbage",
])
def test_cleanup_never_touches_unproven_rows(cleanup_db, entry):
    before = rows(cleanup_db, "books"), rows(cleanup_db, "users")
    with cleanup_db.begin() as conn:
        assert cleanup_leaked_rows(conn, [entry], TOKEN) == []
    assert (rows(cleanup_db, "books"), rows(cleanup_db, "users")) == before


def test_cleanup_is_noop_when_rollback_worked(cleanup_db):
    created = [("books", 999, make_test_isbn(TOKEN, 5))]   # row never committed
    before = rows(cleanup_db, "books")
    with cleanup_db.begin() as conn:
        assert cleanup_leaked_rows(conn, created, TOKEN) == []
    assert rows(cleanup_db, "books") == before


def test_cleanup_raises_and_changes_nothing_if_delete_count_unexpected(cleanup_db, monkeypatch):
    class OddResult:
        rowcount = 2

    with cleanup_db.connect() as conn:
        trans = conn.begin()
        real_execute = conn.execute

        def execute(stmt, params=None):
            if str(stmt).startswith("DELETE"):
                real_execute(stmt, params)
                return OddResult()
            return real_execute(stmt, params)

        monkeypatch.setattr(conn, "execute", execute)
        with pytest.raises(UnsafeDatabaseOperation):
            cleanup_leaked_rows(conn, [("books", 20, make_test_isbn(TOKEN, 1))], TOKEN)
        trans.rollback()
    assert (20, make_test_isbn(TOKEN, 1)) in rows(cleanup_db, "books")   # rolled back


def test_cleanup_statements_pass_live_statement_guard():
    # The only statements cleanup issues must be accepted by the live guard.
    check_live_statement("SELECT 1 FROM books WHERE id = :id AND isbn = :marker")
    check_live_statement("DELETE FROM books WHERE id = :id AND isbn = :marker")


def test_live_conftest_has_no_import_of_conftest_constants():
    """M2: live tests get the run token through fixtures, not `from conftest import`."""
    live = BACKEND.parent / "live_tests" / "test_books_live.py"
    assert "from conftest import" not in live.read_text(encoding="utf-8")
