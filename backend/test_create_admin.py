"""Tests for scripts/create_admin.py (runs against in-memory SQLite only)."""

import json
import os

import pytest
from pwdlib import PasswordHash
from pwdlib.hashers.argon2 import Argon2Hasher

import scripts.create_admin as create_admin_module
from core.security import verify_password
from models.audit_log import AuditLog
from models.user import User
from scripts.create_admin import main
from test_auth import admin_app
from fastapi.testclient import TestClient

STRONG = "Str0ng-pass-123"
# Same pepper the API uses in tests (set in conftest.py), so script-created
# admins can log in through the API. Obviously fake, test-only value.
TEST_PEPPER = os.environ["PASSWORD_PEPPER"]
BASE_ENV = {"DATABASE_URL": "sqlite:///:memory:", "PASSWORD_PEPPER": TEST_PEPPER}


def fake_getpass(*answers):
    """Stand-in for getpass.getpass that returns canned answers and records calls."""
    it = iter(answers)
    calls = []

    def _getpass(prompt=""):
        calls.append(prompt)
        return next(it)

    _getpass.calls = calls
    return _getpass


@pytest.fixture()
def run(db_session):
    """Run the script's main() against the test session."""
    def _run(*argv, answers=(STRONG, STRONG), env=None):
        gp = fake_getpass(*answers)
        environ = dict(BASE_ENV) if env is None else env
        code = main(list(argv), getpass_fn=gp, environ=environ,
                    session_factory=lambda: db_session)
        return code, gp
    return _run


def snapshot(db, email):
    """Everything about an account that a refusal must not change."""
    db.expire_all()
    u = db.query(User).filter_by(email=email).one()
    return (u.id, u.role, u.password_hash, u.name, u.is_banned, u.updated_at)


def audit_count(db):
    return db.query(AuditLog).count()


def row_as_text(row):
    """Every column of a database row as one string, for 'no secrets' checks."""
    return " ".join(repr(getattr(row, c.name)) for c in row.__table__.columns)


# =============================================================================
# Success paths
# =============================================================================

def test_creates_admin_with_argon2id_hash(run, db_session, capsys):
    code, gp = run("--email", "Root@Example.com", "--name", "Root Admin")
    assert code == 0
    admin = db_session.query(User).filter_by(email="root@example.com").one()
    assert admin.role == "admin"
    assert admin.name == "Root Admin"
    assert admin.password_hash.startswith("$argon2id$")
    assert len(gp.calls) == 2                                   # password + confirmation
    assert f"id={admin.id}" in capsys.readouterr().out


def test_created_admin_can_login_and_pass_require_admin(run, client):
    run("--email", "root@example.com", "--name", "Root Admin")
    res = client.post("/api/auth/login", json={"email": "root@example.com", "password": STRONG})
    assert res.status_code == 200
    token = res.json()["access_token"]
    assert TestClient(admin_app).get(
        "/admin-only", headers={"Authorization": f"Bearer {token}"}).status_code == 200


def test_password_from_admin_password_env(run, db_session):
    code, gp = run("--email", "root@example.com", "--name", "Root Admin",
                   env={**BASE_ENV, "ADMIN_PASSWORD": STRONG})
    assert code == 0
    assert gp.calls == []                                       # no prompt when env var is set
    stored = db_session.query(User).filter_by(email="root@example.com").one().password_hash
    assert verify_password(STRONG, stored, pepper=TEST_PEPPER)


def test_promote_existing_user_keeps_password_hash(run, db_session, create_user, capsys):
    user = create_user(email="sam@example.com", name="Sam", role="user")
    old_hash = user.password_hash

    code, gp = run("--email", "sam@example.com", "--promote")

    assert code == 0
    assert gp.calls == []                                       # promotion never asks for a password
    db_session.expire_all()
    promoted = db_session.get(User, user.id)
    assert promoted.role == "admin"
    assert promoted.password_hash == old_hash
    assert promoted.name == "Sam"

    entry = db_session.query(AuditLog).filter_by(action="admin_promoted").one()
    assert entry.actor_id is None
    assert entry.target_type == "user" and entry.target_id == str(user.id)
    assert entry.details == {"email": "sam@example.com", "previous_role": "user", "via": "cli"}
    text = row_as_text(entry) + json.dumps(entry.details)
    assert old_hash not in text and "$argon2" not in text
    out = capsys.readouterr()
    assert old_hash not in out.out + out.err


# =============================================================================
# admin_created audit entry
# =============================================================================

def test_create_admin_writes_audit_entry(run, db_session):
    code, _ = run("--email", "Root@Example.com", "--name", "Root Admin")
    assert code == 0

    admin = db_session.query(User).filter_by(email="root@example.com").one()
    entries = db_session.query(AuditLog).filter_by(action="admin_created").all()
    assert len(entries) == 1
    entry = entries[0]

    assert entry.actor_id is None                   # no logged-in user did this
    assert entry.target_type == "user"
    assert entry.target_id == str(admin.id)
    assert entry.user_agent == "scripts/create_admin.py"
    assert entry.created_at is not None
    assert entry.details == {"email": "root@example.com", "via": "cli"}

    # No password, hash or pepper in ANY column of the audit row.
    text = row_as_text(entry) + json.dumps(entry.details)
    assert STRONG not in text
    assert admin.password_hash not in text
    assert "$argon2" not in text
    assert TEST_PEPPER not in text
    for key in entry.details:
        assert not any(w in key.lower() for w in ("password", "hash", "token", "secret", "pepper"))


def test_admin_not_created_if_audit_write_fails(run, db_session, monkeypatch):
    def boom(*args, **kwargs):
        raise RuntimeError("audit store unavailable")

    monkeypatch.setattr(create_admin_module, "log_event", boom)
    code, _ = run("--email", "root@example.com", "--name", "Root Admin")

    assert code == 1
    db_session.rollback()
    assert db_session.query(User).count() == 0       # user + audit are one transaction
    assert db_session.query(AuditLog).count() == 0


# =============================================================================
# PASSWORD_PEPPER
# =============================================================================

def test_script_hash_uses_pepper(run, db_session):
    run("--email", "root@example.com", "--name", "Root Admin")
    stored = db_session.query(User).filter_by(email="root@example.com").one().password_hash

    assert stored.startswith("$argon2id$")
    assert verify_password(STRONG, stored, pepper=TEST_PEPPER)            # verifies with the pepper
    assert not verify_password(STRONG, stored, pepper="x" * 40)           # wrong pepper fails
    assert not PasswordHash((Argon2Hasher(),)).verify(STRONG, stored)     # plain Argon2id, no pepper, fails


def test_script_admin_can_log_in_through_api(run, client):
    # Same pepper and hashing code as signup, so the login endpoint accepts it.
    run("--email", "root@example.com", "--name", "Root Admin")
    res = client.post("/api/auth/login", json={"email": "root@example.com", "password": STRONG})
    assert res.status_code == 200


@pytest.mark.parametrize("pepper_env", [
    {},                                  # missing
    {"PASSWORD_PEPPER": ""},             # empty
    {"PASSWORD_PEPPER": "too-short"},    # under 32 characters
])
def test_refuses_missing_or_weak_pepper(run, db_session, capsys, pepper_env):
    env = {"DATABASE_URL": "sqlite:///:memory:", **pepper_env}
    code, gp = run("--email", "root@example.com", "--name", "Root Admin", env=env)

    assert code == 2
    err = capsys.readouterr().err
    assert "PASSWORD_PEPPER" in err
    if pepper_env.get("PASSWORD_PEPPER"):
        assert pepper_env["PASSWORD_PEPPER"] not in err  # names the variable, never its value
    assert gp.calls == []                                # stops before asking for a password
    assert db_session.query(User).count() == 0


def test_pepper_never_stored_or_printed(run, db_session, capsys):
    run("--email", "root@example.com", "--name", "Root Admin")
    out = capsys.readouterr()

    admin = db_session.query(User).filter_by(email="root@example.com").one()
    audit_text = " ".join(row_as_text(a) for a in db_session.query(AuditLog).all())

    assert TEST_PEPPER not in out.out + out.err
    assert TEST_PEPPER not in row_as_text(admin)          # not in the user row or the hash
    assert TEST_PEPPER not in audit_text
    assert STRONG not in out.out + out.err


def test_pepper_has_no_command_line_option(run, db_session):
    with pytest.raises(SystemExit) as exc:
        run("--email", "root@example.com", "--name", "Root Admin", "--pepper", TEST_PEPPER)
    assert exc.value.code == 2
    assert db_session.query(User).count() == 0


# =============================================================================
# Refusals: existing accounts
# =============================================================================

def test_refuses_existing_user_without_promote(run, db_session, create_user, capsys):
    create_user(email="sam@example.com", role="user")
    before, audits = snapshot(db_session, "sam@example.com"), audit_count(db_session)

    code, gp = run("--email", "sam@example.com", "--name", "Sam")

    assert code == 1
    assert "--promote" in capsys.readouterr().err
    assert snapshot(db_session, "sam@example.com") == before   # role, hash, name untouched
    assert audit_count(db_session) == audits                    # nothing logged
    assert gp.calls == []                                       # never asked for a password


def test_existing_email_matched_case_insensitively(run, db_session, create_user):
    create_user(email="sam@example.com", role="user")
    before = snapshot(db_session, "sam@example.com")

    code, _ = run("--email", "  SAM@Example.COM ", "--name", "Sam")

    assert code == 1
    assert snapshot(db_session, "sam@example.com") == before
    assert db_session.query(User).count() == 1                  # no second account


@pytest.mark.parametrize("extra", [[], ["--promote"]])
def test_refuses_existing_admin(run, db_session, create_user, capsys, extra):
    create_user(email="boss@example.com", role="admin")
    before, audits = snapshot(db_session, "boss@example.com"), audit_count(db_session)

    code, gp = run("--email", "boss@example.com", "--name", "Boss", *extra)

    assert code == 1
    assert "already an admin" in capsys.readouterr().err
    assert snapshot(db_session, "boss@example.com") == before
    assert audit_count(db_session) == audits
    assert gp.calls == []


def test_promote_refuses_unknown_email(run, db_session, capsys):
    code, gp = run("--email", "nobody@example.com", "--promote")

    assert code == 1
    assert "no such user" in capsys.readouterr().err.lower()
    assert db_session.query(User).count() == 0                  # typo never creates an admin
    assert audit_count(db_session) == 0
    assert gp.calls == []


def test_promote_refuses_banned_user(run, db_session, create_user, capsys):
    create_user(email="bad@example.com", role="user", is_banned=True)
    before = snapshot(db_session, "bad@example.com")

    code, _ = run("--email", "bad@example.com", "--promote")

    assert code == 1
    assert "banned" in capsys.readouterr().err
    assert snapshot(db_session, "bad@example.com") == before    # still role=user, still banned


# =============================================================================
# Refusals: password and input validation
# =============================================================================

@pytest.mark.parametrize("weak", [
    "short1",            # under 8 characters
    "lettersonly",       # no digit
    "1234567890",        # no letter
    "a1" * 65,           # over 128 characters
])
def test_refuses_weak_password(run, db_session, weak):
    code, _ = run("--email", "new@example.com", "--name", "New", answers=(weak, weak))

    assert code == 1
    assert db_session.query(User).count() == 0
    assert audit_count(db_session) == 0


def test_refuses_password_mismatch(run, db_session, capsys):
    code, _ = run("--email", "new@example.com", "--name", "New",
                  answers=(STRONG, STRONG + "x"))

    assert code == 1
    assert "do not match" in capsys.readouterr().err
    assert db_session.query(User).count() == 0


def test_refuses_empty_password(run, db_session):
    code, _ = run("--email", "new@example.com", "--name", "New", answers=("", ""))

    assert code == 1
    assert db_session.query(User).count() == 0


def test_refuses_weak_admin_password_env(run, db_session):
    env = {**BASE_ENV, "ADMIN_PASSWORD": "weak"}
    code, gp = run("--email", "new@example.com", "--name", "New", env=env)

    assert code == 1
    assert gp.calls == []                                       # env var used, no prompt
    assert db_session.query(User).count() == 0


@pytest.mark.parametrize("argv", [
    ["--email", "not-an-email", "--name", "New"],
    ["--email", "new@example.com", "--name", "   "],
    ["--email", "new@example.com"],                             # --name required to create
    ["--email", "new@example.com", "--name", "N" * 101],        # name too long
])
def test_refuses_invalid_identity(run, db_session, argv):
    code, _ = run(*argv)

    assert code in (1, 2)
    assert db_session.query(User).count() == 0


def test_rejects_password_on_command_line(run, db_session):
    # No --password option exists; argparse refuses unknown arguments.
    with pytest.raises(SystemExit) as exc:
        run("--email", "new@example.com", "--name", "New", "--password", STRONG)

    assert exc.value.code == 2
    assert db_session.query(User).count() == 0


# =============================================================================
# Refusals: configuration
# =============================================================================

def test_refuses_missing_database_url(run, db_session, capsys):
    code, gp = run("--email", "new@example.com", "--name", "New", env={})

    assert code == 2
    assert "DATABASE_URL" in capsys.readouterr().err
    assert gp.calls == []                                       # stops before prompting
    assert db_session.query(User).count() == 0


# =============================================================================
# No secrets in output
# =============================================================================

def test_refusal_output_never_contains_password(run, capsys):
    run("--email", "new@example.com", "--name", "New", answers=(STRONG, STRONG + "x"))

    out = capsys.readouterr()
    assert STRONG not in out.out + out.err
    assert "$argon2" not in out.out + out.err
