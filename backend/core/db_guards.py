"""Database safety guards for automated tests.

Two independent protections:

1. SQLite-only mode (the normal automated test suite, backend/conftest.py)
   - assert_sqlite_memory(): refuses schema resets on anything except an
     in-memory SQLite database.
   - install_sqlite_only_guards(): process-wide SQLAlchemy hooks that refuse to
     open a connection to, or run a statement on, any non-SQLite database.

2. Live mode (the opt-in Supabase smoke tests in live_tests/)
   - check_live_statement() / install_statement_guard(): refuse schema changes
     (CREATE, DROP, ALTER, TRUNCATE, ...) and DELETE/UPDATE without WHERE
     *before* the statement is sent to the server.
   - live_tests_enabled(): live tests run only with BOTH the --live flag and
     LIBTRACK_LIVE_TESTS=1.

Error messages name the database backend (e.g. "postgresql") but never the
URL, host or credentials.
"""

import re
import secrets
from typing import Iterable, Mapping

from sqlalchemy import event, text
from sqlalchemy.engine import Engine, make_url


class UnsafeDatabaseOperation(RuntimeError):
    """Raised when a test would touch a database it must not touch."""


# ---------------------------------------------------------------------------
# SQLite-only mode
# ---------------------------------------------------------------------------
def _url_of(target):
    url = getattr(target, "url", target)
    return make_url(url) if isinstance(url, str) else url


def is_sqlite_memory(target) -> bool:
    """True if target (Engine, Connection, URL or URL string) is in-memory SQLite."""
    try:
        url = _url_of(target)
        return url.get_backend_name() == "sqlite" and url.database in (None, "", ":memory:")
    except Exception:
        return False


def backend_name(target) -> str:
    try:
        return _url_of(target).get_backend_name()
    except Exception:
        return "unknown"


def assert_sqlite_memory(target, action: str) -> None:
    if not is_sqlite_memory(target):
        raise UnsafeDatabaseOperation(
            f"Refusing to {action}: automated tests may only use an in-memory SQLite "
            f"database, but this engine uses '{backend_name(target)}'."
        )


SQLITE_ONLY_ACTIVE = False
BLOCKED_ATTEMPTS = 0


def _block(what: str, backend: str) -> None:
    global BLOCKED_ATTEMPTS
    BLOCKED_ATTEMPTS += 1
    raise UnsafeDatabaseOperation(
        f"Blocked {what} to a '{backend}' database: automated tests are SQLite-only."
    )


def _on_connect(dialect, conn_rec, cargs, cparams):
    if dialect.name != "sqlite":
        _block("connection", dialect.name)


def _on_execute(conn, cursor, statement, parameters, context, executemany):
    if conn.dialect.name != "sqlite":
        _block("statement", conn.dialect.name)


def install_sqlite_only_guards() -> None:
    """Refuse every connection/statement to a non-SQLite database, process-wide.

    Hooks the Engine class, so engines created later are covered too. The
    do_connect hook fires before the network connection is attempted.
    """
    global SQLITE_ONLY_ACTIVE
    if SQLITE_ONLY_ACTIVE:
        return
    event.listen(Engine, "do_connect", _on_connect)
    event.listen(Engine, "before_cursor_execute", _on_execute)
    SQLITE_ONLY_ACTIVE = True


# ---------------------------------------------------------------------------
# Live mode
# ---------------------------------------------------------------------------
_BLOCKED_START = re.compile(
    r"^(CREATE|DROP|ALTER|TRUNCATE|GRANT|REVOKE|COMMENT|VACUUM|REINDEX|CLUSTER|"
    r"REFRESH|LOCK|COPY|DO|CALL|IMPORT|SECURITY|REASSIGN|DISCARD|LISTEN|NOTIFY|LOAD)\b",
    re.IGNORECASE,
)
_ANYWHERE_BLOCKED = re.compile(r"\b(TRUNCATE|DROP|ALTER)\b", re.IGNORECASE)
_WHERE = re.compile(r"\bWHERE\b", re.IGNORECASE)
_MODIFY = re.compile(r"\b(DELETE|UPDATE)\b", re.IGNORECASE)


def _strip_sql_comments(sql: str) -> str:
    sql = re.sub(r"/\*.*?\*/", " ", sql, flags=re.DOTALL)
    return re.sub(r"--[^\n]*", " ", sql)


def check_live_statement(sql: str) -> None:
    """Raise UnsafeDatabaseOperation for statements live tests must never run.

    Deliberately conservative: a false positive only fails a test, a false
    negative could damage production data.
    """
    text = _strip_sql_comments(str(sql))
    for statement in text.split(";"):
        s = statement.strip().lstrip("(").strip()
        if not s:
            continue
        if _BLOCKED_START.match(s) or _ANYWHERE_BLOCKED.search(s):
            raise UnsafeDatabaseOperation("Live tests must not change the database schema.")
        if _MODIFY.search(s) and not _WHERE.search(s):
            raise UnsafeDatabaseOperation("Live tests must not DELETE/UPDATE without a WHERE clause.")


def install_statement_guard(engine) -> None:
    """Check every statement on this engine before it is sent to the server."""

    def _guard(conn, cursor, statement, parameters, context, executemany):
        check_live_statement(statement)

    event.listen(engine, "before_cursor_execute", _guard)


def live_tests_enabled(live_flag: bool, environ: Mapping[str, str]) -> bool:
    """Live tests need BOTH `--live` and LIBTRACK_LIVE_TESTS=1."""
    return bool(live_flag) and environ.get("LIBTRACK_LIVE_TESTS") == "1"


# ---------------------------------------------------------------------------
# Live-test record markers and emergency cleanup
# ---------------------------------------------------------------------------
# Every record a live test creates carries the run token in a fixed format.
# Cleanup only ever touches a row whose id AND marker column both match an
# entry the test registered, and whose marker matches this run's exact format.
_RUN_TOKEN_RE = re.compile(r"[0-9a-f]{8}")


def new_run_token() -> str:
    """8 lowercase hex characters identifying one live test run."""
    return secrets.token_hex(4)


def _check_token(token: str) -> str:
    if not isinstance(token, str) or not _RUN_TOKEN_RE.fullmatch(token):
        raise ValueError("run token must be 8 lowercase hex characters")
    return token


def make_test_isbn(token: str, n: int) -> str:
    """13 characters: 'T' + 8-hex run token + 4-digit counter (real ISBNs are digits)."""
    _check_token(token)
    if not 1 <= n <= 9999:
        raise ValueError("counter must be between 1 and 9999")
    return f"T{token}{n:04d}"


def is_test_isbn(value, token: str) -> bool:
    return isinstance(value, str) and re.fullmatch(rf"T{_check_token(token)}\d{{4}}", value) is not None


def make_test_email(token: str, n: int) -> str:
    _check_token(token)
    if n < 1:
        raise ValueError("counter must be positive")
    return f"libtrack-test+lt{token}-{n}@example.com"


def is_test_email(value, token: str) -> bool:
    return isinstance(value, str) and re.fullmatch(
        rf"libtrack-test\+lt{_check_token(token)}-\d+@example\.com", value) is not None


# table -> (marker column, matcher). Only these tables can ever be cleaned up.
CLEANUP_MARKERS = {
    "books": ("isbn", is_test_isbn),
    "users": ("email", is_test_email),
}


def cleanup_leaked_rows(conn, created: Iterable, token: str) -> list:
    """Delete test rows that were unexpectedly committed. Returns [(table, id)].

    A registered entry (table, id, marker) is only acted on when:
      * the table is in CLEANUP_MARKERS,
      * id is a plain integer,
      * marker matches THIS run's exact marker format, and
      * a row exists whose primary key AND marker column both equal the entry.
    Each delete must affect exactly one row, otherwise it raises (the caller's
    transaction is then rolled back). The caller decides whether to commit.
    """
    _check_token(token)
    leaked = []
    for entry in created:
        try:
            table, row_id, marker = entry
        except (TypeError, ValueError):
            continue
        spec = CLEANUP_MARKERS.get(table)
        if spec is None or type(row_id) is not int:
            continue
        column, matches = spec
        if not matches(marker, token):
            continue                    # cannot prove this row belongs to this run
        params = {"id": row_id, "marker": marker}
        found = conn.execute(
            text(f"SELECT 1 FROM {table} WHERE id = :id AND {column} = :marker"), params
        ).first()
        if found is None:
            continue
        result = conn.execute(
            text(f"DELETE FROM {table} WHERE id = :id AND {column} = :marker"), params
        )
        if result.rowcount != 1:
            raise UnsafeDatabaseOperation(
                f"Emergency cleanup expected to delete exactly 1 row from {table}, "
                f"got {result.rowcount}; nothing was committed."
            )
        leaked.append((table, row_id))
    return leaked
