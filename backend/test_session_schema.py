"""Schema tests for user_sessions and refresh_tokens (in-memory SQLite only).

These check the database-level rules added in migration 0003; the session
logic itself arrives in later Phase 2 steps.
"""

import importlib.util
from contextlib import contextmanager
from datetime import timedelta
from pathlib import Path

import pytest
from sqlalchemy import inspect, text
from sqlalchemy.exc import IntegrityError

from core.db_guards import assert_sqlite_memory
from core.security import hash_password
from database import engine
from models.session import REVOKE_REASONS, RefreshToken, UserSession
from models.user import User, utcnow

HASH_A = "a" * 64
HASH_B = "b" * 64
MIGRATION_0003 = Path(__file__).resolve().parent / "alembic" / "versions" / "0003_sessions_refresh_tokens.py"


# ---------------------------------------------------------------------------
# SQLite foreign-key enforcement, without leaking into other tests
# ---------------------------------------------------------------------------
# The test engine uses StaticPool: every session shares ONE SQLite connection,
# so a PRAGMA set here would persist for every later test. SQLite also silently
# ignores `PRAGMA foreign_keys` while a transaction is open (verified), so the
# setting is only changed when no transaction is active, and every change is
# read back and checked.
#
# The raw connection is taken from the session itself. Borrowing it through
# `with engine.connect():` would return it to the pool on exit, and the pool
# ROLLS BACK the shared connection on return, silently discarding the
# session's open transaction (found while writing these tests).

def _raw_sqlite_connection(session):
    assert_sqlite_memory(engine, "change SQLite PRAGMAs")
    return session.connection().connection.dbapi_connection


def _foreign_keys_state(raw) -> bool:
    return bool(raw.execute("PRAGMA foreign_keys").fetchone()[0])


def _set_foreign_keys(raw, enabled: bool) -> None:
    if raw.in_transaction:
        raise RuntimeError("cannot change PRAGMA foreign_keys inside an open transaction")
    raw.execute(f"PRAGMA foreign_keys = {'ON' if enabled else 'OFF'}")
    if _foreign_keys_state(raw) is not enabled:
        raise RuntimeError("PRAGMA foreign_keys did not take effect")


@contextmanager
def sqlite_foreign_keys(session):
    """Enable FK enforcement for the block, then restore the original setting.

    On exit any open transaction is rolled back first (uncommitted test data is
    discarded), so the restore can never be silently ignored.
    """
    raw = _raw_sqlite_connection(session)
    if raw.in_transaction:
        raise RuntimeError("sqlite_foreign_keys() must start with no open transaction")
    original = _foreign_keys_state(raw)
    _set_foreign_keys(raw, True)
    try:
        yield session
    finally:
        session.rollback()
        if raw.in_transaction:
            raw.rollback()
        _set_foreign_keys(raw, original)


@pytest.fixture()
def fk_on(db_session):
    """db_session with SQLite foreign keys enforced for this test only."""
    with sqlite_foreign_keys(db_session) as session:
        yield session


@pytest.fixture(autouse=True)
def no_foreign_key_leak():
    """Leak detector: after EVERY test in this file, foreign-key enforcement must
    be back off. If a test leaked it, switch it off (so later tests are not
    affected) and fail that test. Runs after all other fixtures are torn down."""
    yield
    with engine.connect() as conn:          # all sessions are closed by now
        raw = conn.connection.dbapi_connection
        if raw.in_transaction:
            raw.rollback()
        leaked = _foreign_keys_state(raw)
        if leaked:
            raw.execute("PRAGMA foreign_keys = OFF")
    assert not leaked, "PRAGMA foreign_keys leaked out of this test"


@pytest.fixture()
def user(db_session):
    u = User(email="sess@example.com", name="S", password_hash=hash_password("Passw0rd-x"), role="user")
    db_session.add(u)
    db_session.commit()
    return u


def make_session(db, user, **kw):
    now = utcnow()
    s = UserSession(user_id=user.id, expires_at=kw.pop("expires_at", now + timedelta(days=30)), **kw)
    db.add(s)
    db.flush()
    return s


def make_token(db, session, token_hash=HASH_A, **kw):
    t = RefreshToken(session_id=session.id, token_hash=token_hash,
                     expires_at=kw.pop("expires_at", utcnow() + timedelta(days=7)), **kw)
    db.add(t)
    db.flush()
    return t


def test_tables_exist_with_expected_columns(reset_db):
    insp = inspect(engine)
    assert {c["name"] for c in insp.get_columns("user_sessions")} == {
        "id", "user_id", "created_at", "last_used_at", "expires_at", "revoked_at",
        "revoked_reason", "created_ip", "last_ip", "user_agent"}
    assert {c["name"] for c in insp.get_columns("refresh_tokens")} == {
        "id", "session_id", "token_hash", "created_at", "expires_at", "rotated_at", "replaced_by_id"}


def test_no_raw_token_column(reset_db):
    cols = {c["name"] for t in ("user_sessions", "refresh_tokens") for c in inspect(engine).get_columns(t)}
    assert not any(c in cols for c in ("token", "refresh_token", "raw_token", "value"))


def test_valid_session_and_token(db_session, user):
    s = make_session(db_session, user, created_ip="203.0.113.5", user_agent="pytest")
    t = make_token(db_session, s)
    db_session.commit()
    assert s.revoked_at is None and t.rotated_at is None and t.replaced_by_id is None


@pytest.mark.parametrize("reason", REVOKE_REASONS)
def test_every_known_revoke_reason_allowed(db_session, user, reason):
    make_session(db_session, user, revoked_at=utcnow(), revoked_reason=reason)
    db_session.commit()


def test_unknown_revoke_reason_rejected(db_session, user):
    with pytest.raises(IntegrityError):
        make_session(db_session, user, revoked_at=utcnow(), revoked_reason="because")


@pytest.mark.parametrize("kw", [
    {"revoked_at": None, "revoked_reason": "logout"},     # reason without time
    {"revoked_at": "now", "revoked_reason": None},        # time without reason
])
def test_revocation_fields_must_be_set_together(db_session, user, kw):
    if kw["revoked_at"] == "now":
        kw["revoked_at"] = utcnow()
    with pytest.raises(IntegrityError):
        make_session(db_session, user, **kw)


def test_session_must_expire_after_creation(db_session, user):
    now = utcnow()
    with pytest.raises(IntegrityError):
        make_session(db_session, user, created_at=now, expires_at=now - timedelta(seconds=1))


def test_session_requires_user(db_session):
    with pytest.raises(IntegrityError):
        db_session.add(UserSession(user_id=None, expires_at=utcnow() + timedelta(days=1)))
        db_session.flush()


@pytest.mark.parametrize("bad_hash", ["", "a" * 63, "a" * 65, "short"])
def test_token_hash_must_be_64_chars(db_session, user, bad_hash):
    s = make_session(db_session, user)
    with pytest.raises(IntegrityError):
        make_token(db_session, s, token_hash=bad_hash)


def test_token_hash_unique(db_session, user):
    s = make_session(db_session, user)
    make_token(db_session, s, HASH_A)
    with pytest.raises(IntegrityError):
        make_token(db_session, s, HASH_A)


def test_token_must_expire_after_creation(db_session, user):
    s = make_session(db_session, user)
    now = utcnow()
    with pytest.raises(IntegrityError):
        make_token(db_session, s, created_at=now, expires_at=now)


def test_rotation_chain(db_session, user):
    s = make_session(db_session, user)
    old = make_token(db_session, s, HASH_A)
    new = make_token(db_session, s, HASH_B)
    old.rotated_at, old.replaced_by_id = utcnow(), new.id
    db_session.commit()
    assert db_session.get(RefreshToken, old.id).replaced_by_id == new.id


def test_deleting_user_cascades_to_sessions_and_tokens(fk_on, user):
    s = make_session(fk_on, user)
    make_token(fk_on, s)
    fk_on.commit()
    fk_on.execute(text("DELETE FROM users WHERE id = :id"), {"id": user.id})
    fk_on.commit()
    assert fk_on.query(UserSession).count() == 0
    assert fk_on.query(RefreshToken).count() == 0


def test_deleting_replacement_token_sets_null(fk_on, user):
    s = make_session(fk_on, user)
    old = make_token(fk_on, s, HASH_A)
    new = make_token(fk_on, s, HASH_B)
    old.rotated_at, old.replaced_by_id = utcnow(), new.id
    fk_on.commit()
    fk_on.execute(text("DELETE FROM refresh_tokens WHERE id = :id"), {"id": new.id})
    fk_on.commit()
    fk_on.expire_all()
    assert fk_on.get(RefreshToken, old.id).replaced_by_id is None


def test_reprs_never_include_token_hash(db_session, user):
    s = make_session(db_session, user)
    t = make_token(db_session, s)
    assert HASH_A not in repr(t) and HASH_A not in repr(s)


def test_existing_tables_unchanged(reset_db):
    insp = inspect(engine)
    assert {"books", "users", "audit_logs", "user_sessions", "refresh_tokens"} <= set(insp.get_table_names())
    # 11 original + owner_id, group_id, assigned_to_id + is_hidden, hidden_reason (migration 0005)
    assert len(insp.get_columns("books")) == 16
    assert len(insp.get_columns("users")) == 12
    assert len(insp.get_columns("audit_logs")) == 9


# =============================================================================
# P1: replaced_by_id integrity
# =============================================================================

def test_token_cannot_replace_itself(db_session, user):
    s = make_session(db_session, user)
    t = make_token(db_session, s)
    t.rotated_at, t.replaced_by_id = utcnow(), t.id
    with pytest.raises(IntegrityError):
        db_session.flush()


def test_replacement_requires_rotated_at(db_session, user):
    s = make_session(db_session, user)
    old = make_token(db_session, s, HASH_A)
    new = make_token(db_session, s, HASH_B)
    old.replaced_by_id = new.id                      # rotated_at left NULL
    with pytest.raises(IntegrityError):
        db_session.flush()


def test_rotated_without_replacement_allowed(db_session, user):
    # e.g. the token was rotated but the replacement was later deleted (SET NULL)
    s = make_session(db_session, user)
    t = make_token(db_session, s)
    t.rotated_at = utcnow()
    db_session.commit()


# =============================================================================
# P2: revocation reasons identical in model and migration
# =============================================================================

def _load_migration_0003():
    spec = importlib.util.spec_from_file_location("migration_0003_for_tests", MIGRATION_0003)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)                  # defines constants only; nothing runs
    return module


def test_revoke_reasons_identical_in_model_and_migration():
    migration = _load_migration_0003()
    assert migration._REVOKE_REASONS == REVOKE_REASONS
    assert migration._REASONS_SQL == ", ".join(f"'{r}'" for r in REVOKE_REASONS)


def test_revoke_reason_check_sql_identical_in_model_and_migration():
    migration = _load_migration_0003()
    model_check = next(c for c in UserSession.__table__.constraints
                       if c.name == "ck_user_sessions_revoked_reason")
    assert str(model_check.sqltext) == f"revoked_reason IS NULL OR revoked_reason IN ({migration._REASONS_SQL})"


# =============================================================================
# P3: index on replaced_by_id
# =============================================================================

def test_replaced_by_id_index_exists(reset_db):
    indexes = {i["name"]: i for i in inspect(engine).get_indexes("refresh_tokens")}
    assert "ix_refresh_tokens_replaced_by_id" in indexes
    assert indexes["ix_refresh_tokens_replaced_by_id"]["column_names"] == ["replaced_by_id"]
    assert not indexes["ix_refresh_tokens_replaced_by_id"]["unique"]


def test_replaced_by_id_index_in_migration():
    source = MIGRATION_0003.read_text(encoding="utf-8")
    assert 'op.create_index("ix_refresh_tokens_replaced_by_id", "refresh_tokens", ["replaced_by_id"]' in source
    assert 'op.drop_index("ix_refresh_tokens_replaced_by_id", table_name="refresh_tokens")' in source


# =============================================================================
# P4: foreign-key enforcement never leaks
# =============================================================================

def _fk_now(session):
    return _foreign_keys_state(_raw_sqlite_connection(session))


def test_reading_raw_connection_never_discards_open_transaction(db_session, user):
    """Regression: borrowing the connection through the pool rolled back the session."""
    make_session(db_session, user)                   # INSERT opens a transaction
    raw = _raw_sqlite_connection(db_session)
    assert raw.in_transaction is True
    assert db_session.query(UserSession).count() == 1   # pending row still there
    db_session.rollback()


def test_foreign_keys_enabled_only_inside_block(db_session):
    assert _fk_now(db_session) is False
    with sqlite_foreign_keys(db_session):
        assert _fk_now(db_session) is True
    assert _fk_now(db_session) is False


def test_foreign_keys_restored_when_block_leaves_transaction_open(db_session, user):
    with sqlite_foreign_keys(db_session):
        make_session(db_session, user)               # INSERT opens a transaction, not committed
        assert _raw_sqlite_connection(db_session).in_transaction is True
    assert _raw_sqlite_connection(db_session).in_transaction is False
    assert _fk_now(db_session) is False
    assert db_session.query(UserSession).count() == 0   # uncommitted row was discarded


def test_foreign_keys_restored_after_exception(db_session):
    with pytest.raises(ZeroDivisionError):
        with sqlite_foreign_keys(db_session):
            1 / 0
    assert _fk_now(db_session) is False


def test_foreign_keys_restored_after_integrity_error(db_session, user):
    with pytest.raises(IntegrityError):
        with sqlite_foreign_keys(db_session):
            db_session.add(UserSession(user_id=999, expires_at=utcnow() + timedelta(days=1)))
            db_session.flush()                       # FK violation while enforcement is on
    assert _fk_now(db_session) is False


def test_foreign_keys_refuses_to_start_in_open_transaction(db_session, user):
    make_session(db_session, user)                   # open transaction
    with pytest.raises(RuntimeError, match="no open transaction"):
        with sqlite_foreign_keys(db_session):
            pass
    assert db_session.query(UserSession).count() == 1   # refused without discarding work
    db_session.rollback()
    assert _fk_now(db_session) is False


def test_set_foreign_keys_refuses_inside_transaction(db_session, user):
    make_session(db_session, user)
    try:
        with pytest.raises(RuntimeError, match="inside an open transaction"):
            _set_foreign_keys(_raw_sqlite_connection(db_session), True)
    finally:
        db_session.rollback()
    assert _fk_now(db_session) is False


def test_foreign_keys_off_after_fk_on_tests(db_session):
    """Runs after the fk_on tests above (pytest keeps file order): nothing leaked.
    (The autouse no_foreign_key_leak fixture also checks this after every test.)"""
    assert _fk_now(db_session) is False
