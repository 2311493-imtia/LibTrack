"""Email normalisation is identical across signup, login and create_admin (F1)."""

import os

import pytest

from conftest import DEFAULT_PASSWORD
from core.email import (
    MAX_EMAIL_LENGTH,
    InvalidEmailError,
    normalize_email,
    normalize_email_for_lookup,
)
from models.audit_log import AuditLog
from models.user import User
from scripts.create_admin import main as create_admin_main

PW = "Ema1l-test-pass"
PEPPER = os.environ["PASSWORD_PEPPER"]   # fake test value from conftest.py

PUNYCODE = "user@xn--bcher-kva.de"        # ASCII form of user@bücher.de
UNICODE = "user@bücher.de"            # user@bücher.de
NFD = "café@example.com"            # "café" with a combining accent
NFC = "café@example.com"             # "café" as a single character


def signup(client, email, password=PW, name="Test"):
    return client.post("/api/auth/signup", json={"email": email, "name": name, "password": password})


def login(client, email, password=PW):
    return client.post("/api/auth/login", json={"email": email, "password": password})


def run_script(db_session, *argv):
    env = {"DATABASE_URL": "sqlite:///:memory:", "PASSWORD_PEPPER": PEPPER, "ADMIN_PASSWORD": PW}
    return create_admin_main(list(argv), environ=env, session_factory=lambda: db_session)


# =============================================================================
# The shared function
# =============================================================================

@pytest.mark.parametrize("raw, expected", [
    ("sam@example.com", "sam@example.com"),
    ("SAM@EXAMPLE.COM", "sam@example.com"),            # uppercase
    ("Sam.Smith@Example.Com", "sam.smith@example.com"),  # mixed case
    ("  sam@example.com", "sam@example.com"),          # leading spaces
    ("sam@example.com   ", "sam@example.com"),         # trailing spaces
    ("\t SAM@Example.COM \n", "sam@example.com"),      # both + tabs/newlines
    (PUNYCODE, UNICODE),                               # IDN: ASCII form -> Unicode
    ("USER@XN--BCHER-KVA.DE", UNICODE),
    (UNICODE.upper(), UNICODE),
    (NFD, NFC),                                        # Unicode NFC normalisation
])
def test_normalize_email(raw, expected):
    assert normalize_email(raw) == expected


def test_normalize_email_is_idempotent():
    for raw in ("  SAM@Example.COM ", PUNYCODE, NFD):
        once = normalize_email(raw)
        assert normalize_email(once) == once


@pytest.mark.parametrize("raw", [
    "", "   ", "not-an-email", "a@", "@example.com", "a b@example.com",
    "a@example.com, b@example.com",
    "x" * 250 + "@example.com",                        # over 254 characters
    None, 123,
])
def test_normalize_email_rejects_invalid(raw):
    with pytest.raises(InvalidEmailError):
        normalize_email(raw)


def test_lookup_matches_normalize_for_valid_emails():
    for raw in ("  SAM@Example.COM ", PUNYCODE, NFD):
        assert normalize_email_for_lookup(raw) == normalize_email(raw)


def test_lookup_never_raises_for_invalid_input():
    assert normalize_email_for_lookup("  NOT-AN-EMAIL ") == "not-an-email"
    assert len(normalize_email_for_lookup("x" * 1000)) == MAX_EMAIL_LENGTH


# =============================================================================
# Signup and login use the same normalisation
# =============================================================================

def test_signup_uppercase_and_spaces_stored_normalised(client, db_session):
    res = signup(client, "  SAM.Smith@Example.COM  ")
    assert res.status_code == 201
    assert res.json()["email"] == "sam.smith@example.com"
    assert db_session.query(User).one().email == "sam.smith@example.com"


@pytest.mark.parametrize("typed", [
    "sam@example.com",
    "SAM@EXAMPLE.COM",
    "  Sam@Example.com  ",
    "\tsam@EXAMPLE.com\n",
])
def test_login_accepts_any_case_and_spacing(client, typed):
    assert signup(client, "Sam@Example.com").status_code == 201
    assert login(client, typed).status_code == 200


@pytest.mark.parametrize("first, second", [
    ("sam@example.com", "SAM@EXAMPLE.COM"),            # uppercase duplicate
    ("sam@example.com", "  sam@example.com  "),        # spaces duplicate
    ("Sam@Example.com", "  sAM@eXAMPLE.cOM "),          # both
    (PUNYCODE, UNICODE),                               # same mailbox, two IDN spellings
    (UNICODE, PUNYCODE),
    (NFD, NFC),                                        # same mailbox, two Unicode forms
])
def test_signup_duplicates_rejected(client, db_session, first, second):
    assert signup(client, first).status_code == 201
    res = signup(client, second)
    assert res.status_code == 409
    assert db_session.query(User).count() == 1


@pytest.mark.parametrize("signed_up_as, typed_at_login", [
    (PUNYCODE, PUNYCODE),                              # the F1 bug: this used to 401
    (PUNYCODE, UNICODE),
    (UNICODE, PUNYCODE),
    (NFD, NFC),
    (NFC, NFD),
])
def test_idn_and_unicode_login_consistent(client, signed_up_as, typed_at_login):
    assert signup(client, signed_up_as).status_code == 201
    assert login(client, typed_at_login).status_code == 200


def test_login_with_invalid_email_is_generic_401_and_audited(client, db_session):
    res = login(client, "  NOT-AN-EMAIL ")
    assert res.status_code == 401                      # not 422: no hint for attackers
    assert res.json() == {"detail": "Invalid email or password"}
    row = db_session.query(AuditLog).filter_by(action="login_failure").one()
    assert row.actor_id is None
    assert row.details == {"email": "not-an-email", "reason": "unknown_email"}


def test_audit_records_normalised_email(client, db_session):
    signup(client, "  SAM@Example.COM ")
    login(client, "SAM@EXAMPLE.COM  ")
    login(client, " Sam@example.com", password="Wr0ng-password")
    emails = {r.details["email"] for r in db_session.query(AuditLog).all()}
    assert emails == {"sam@example.com"}


# =============================================================================
# create_admin uses the same normalisation
# =============================================================================

def test_script_normalises_uppercase_and_spaces(db_session, client):
    assert run_script(db_session, "--email", "  ROOT@Example.COM ", "--name", "Root") == 0
    assert db_session.query(User).one().email == "root@example.com"
    assert login(client, "Root@EXAMPLE.com").status_code == 200


@pytest.mark.parametrize("script_email, signup_email", [
    ("ROOT@example.com", "root@EXAMPLE.com"),
    ("  root@example.com ", "root@example.com"),
    (PUNYCODE, UNICODE),
    (UNICODE, PUNYCODE),
])
def test_signup_refuses_email_created_by_script(db_session, client, script_email, signup_email):
    assert run_script(db_session, "--email", script_email, "--name", "Root") == 0
    assert signup(client, signup_email).status_code == 409
    db_session.expire_all()
    assert db_session.query(User).count() == 1
    assert db_session.query(User).one().role == "admin"


@pytest.mark.parametrize("signup_email, script_email", [
    ("sam@example.com", "  SAM@EXAMPLE.COM "),
    (UNICODE, PUNYCODE),
    (PUNYCODE, UNICODE),
    (NFD, NFC),
])
def test_script_refuses_email_created_by_signup(db_session, client, signup_email, script_email):
    assert signup(client, signup_email).status_code == 201
    assert run_script(db_session, "--email", script_email, "--name", "Dup") == 1
    db_session.expire_all()
    assert db_session.query(User).count() == 1
    assert db_session.query(User).one().role == "user"


def test_script_promote_finds_user_by_any_spelling(db_session, client):
    assert signup(client, PUNYCODE).status_code == 201
    assert run_script(db_session, "--email", UNICODE.upper(), "--promote") == 0
    db_session.expire_all()
    assert db_session.query(User).one().role == "admin"


def test_script_rejects_invalid_email(db_session):
    assert run_script(db_session, "--email", "not an email", "--name", "X") == 1
    assert db_session.query(User).count() == 0


def test_default_password_fixture_still_logs_in(client, create_user):
    # conftest.create_user also uses normalize_email.
    create_user(email="  Fixture@Example.COM ")
    assert login(client, "fixture@example.com", password=DEFAULT_PASSWORD).status_code == 200
