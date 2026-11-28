"""Create the first LibTrack admin, or promote an existing user to admin.

Public signup always creates role=user; this script is the only way to create
an admin before the admin dashboard exists.

Usage (from the backend/ directory):
    python -m scripts.create_admin --email admin@example.com --name "Admin One"
    python -m scripts.create_admin --email existing@example.com --promote

Configuration comes only from the environment (or backend/.env):
    DATABASE_URL     database to write to (required)
    PASSWORD_PEPPER  must be the SAME value the deployed API uses, otherwise
                     the new admin cannot log in (required, >= 32 chars)
    ADMIN_PASSWORD   optional, for non-interactive use; otherwise you are
                     prompted twice with hidden input

There is deliberately no --password option: command-line arguments end up in
shell history and process listings.

Exit codes: 0 success, 1 refused (nothing changed), 2 configuration/usage error.
"""

import argparse
import getpass
import os
import sys
from pathlib import Path
from typing import Callable, Mapping

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:  # allow `python scripts/create_admin.py`
    sys.path.insert(0, str(BACKEND_DIR))

from core.audit import log_event  # noqa: E402  (no DB import at module load)
from core.config import ConfigError, load_pepper  # noqa: E402
from core.email import InvalidEmailError, normalize_email  # noqa: E402
from core.security import hash_password, password_problem  # noqa: E402

SCRIPT_USER_AGENT = "scripts/create_admin.py"
NAME_MAX_LENGTH = 100

OK, REFUSED, CONFIG_ERROR = 0, 1, 2


def _err(message: str) -> None:
    print(f"Error: {message}", file=sys.stderr)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="python -m scripts.create_admin",
        description="Create a LibTrack admin account, or promote an existing user.",
    )
    parser.add_argument("--email", required=True, help="Admin email address")
    parser.add_argument("--name", help="Display name (required when creating)")
    parser.add_argument(
        "--promote", action="store_true",
        help="Promote an EXISTING user to admin (password unchanged)",
    )
    return parser


def _read_password(getpass_fn: Callable[[str], str], environ: Mapping[str, str]) -> tuple[str | None, str | None]:
    """Return (password, error). Never echoes the password."""
    from_env = environ.get("ADMIN_PASSWORD")
    if from_env is not None:
        password = from_env
    else:
        password = getpass_fn("Admin password: ")
        confirm = getpass_fn("Confirm password: ")
        if password != confirm:
            return None, "Passwords do not match."
    problem = password_problem(password)
    if problem:
        return None, problem
    return password, None


def main(
    argv: list[str] | None = None,
    *,
    getpass_fn: Callable[[str], str] = getpass.getpass,
    environ: Mapping[str, str] | None = None,
    session_factory: Callable | None = None,
) -> int:
    args = build_parser().parse_args(argv)  # unknown args (e.g. --password) -> exit 2

    if environ is None:
        from dotenv import load_dotenv

        load_dotenv(BACKEND_DIR / ".env")  # does not override existing variables
        environ = os.environ

    # Configuration is checked before any prompt or database access.
    if not environ.get("DATABASE_URL"):
        _err("DATABASE_URL is not set.")
        return CONFIG_ERROR
    try:
        pepper = load_pepper(environ)
    except ConfigError as exc:  # message names the variable, never its value
        _err(str(exc))
        return CONFIG_ERROR

    try:
        email = normalize_email(args.email)  # same canonical form as signup/login
    except InvalidEmailError:
        _err("A valid --email is required.")
        return REFUSED

    if session_factory is None:
        from database import SessionLocal as session_factory  # noqa: N811

    from sqlalchemy.exc import IntegrityError
    from models.user import User

    db = session_factory()
    try:
        existing = db.query(User).filter(User.email == email).first()

        # ----- Promote an existing user -----------------------------------
        if args.promote:
            if existing is None:
                _err(f"No such user to promote: {email}. Nothing was created.")
                return REFUSED
            if existing.role == "admin":
                _err(f"{email} is already an admin; nothing changed.")
                return REFUSED
            if existing.is_banned:
                _err(f"{email} is banned; unban the account before promoting it.")
                return REFUSED
            previous_role = existing.role
            existing.role = "admin"  # password hash and name are left untouched
            log_event(
                db, "admin_promoted", actor_id=None, target_type="user", target_id=existing.id,
                details={"email": email, "previous_role": previous_role, "via": "cli"},
                user_agent=SCRIPT_USER_AGENT,
            )
            db.commit()
            print(f"Promoted to admin: id={existing.id} email={existing.email} role={existing.role}")
            return OK

        # ----- Create a new admin ------------------------------------------
        if existing is not None:
            if existing.role == "admin":
                _err(f"{email} is already an admin; nothing changed.")
            else:
                _err(f"An account with {email} already exists; use --promote to make it an admin.")
            return REFUSED

        name = (args.name or "").strip()
        if not name:
            _err("--name is required when creating a new admin.")
            return REFUSED
        if len(name) > NAME_MAX_LENGTH:
            _err(f"--name must be at most {NAME_MAX_LENGTH} characters.")
            return REFUSED

        password, problem = _read_password(getpass_fn, environ)
        if problem:
            _err(problem)
            return REFUSED

        user = User(
            email=email,
            name=name,
            password_hash=hash_password(password, pepper=pepper),
            role="admin",
        )
        del password  # drop our reference as soon as it has been hashed
        db.add(user)
        db.flush()
        # Same transaction as the user insert: both are saved, or neither.
        log_event(
            db, "admin_created", actor_id=None, target_type="user", target_id=user.id,
            details={"email": email, "via": "cli"}, user_agent=SCRIPT_USER_AGENT,
        )
        db.commit()
        print(f"Created admin: id={user.id} email={user.email} role={user.role}")
        return OK

    except IntegrityError:
        db.rollback()
        _err(f"An account with {email} already exists; nothing changed.")
        return REFUSED
    except Exception as exc:  # report the type only; never echo values
        db.rollback()
        _err(f"Failed, nothing changed ({type(exc).__name__}).")
        return REFUSED
    finally:
        db.close()


if __name__ == "__main__":
    sys.exit(main())
