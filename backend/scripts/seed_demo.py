"""Create the instructor demo data in the configured database (Supabase).

Creates, only if they do not exist yet (re-running is safe):
  * 2 admins and 3 normal users (one shared demo password, never printed)
  * 2 library catalogue books, 1 personal book (user1)
  * group "Demo Book Club" owned by user1 with mixed member permissions:
      user2: create + edit + assign,   user3: view only
  * 2 group books, one assigned to user2
Existing rows are never changed: accounts and ISBNs that already exist are skipped.

Usage (from backend/):
    python -m scripts.seed_demo
Needs DATABASE_URL and PASSWORD_PEPPER (same pepper as the deployed app). The
demo password comes from DEMO_PASSWORD or a hidden prompt; it is never a
command-line argument and never printed. Prints only ids, emails and roles.
"""

import getpass
import os
import sys
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from dotenv import load_dotenv  # noqa: E402

load_dotenv(BACKEND_DIR / ".env")   # does not override variables already set

from core.audit import log_event  # noqa: E402
from core.config import ConfigError, load_pepper  # noqa: E402
from core.security import hash_password, password_problem  # noqa: E402

ACCOUNTS = [  # (email, name, role)
    ("admin1@example.com", "Demo Admin One", "admin"),
    ("admin2@example.com", "Demo Admin Two", "admin"),
    ("user1@example.com", "Demo User One", "user"),
    ("user2@example.com", "Demo User Two", "user"),
    ("user3@example.com", "Demo User Three", "user"),
]

CATALOGUE_BOOKS = [
    dict(title="Clean Code", author="Robert C. Martin", isbn="9780132350884", category="Technology",
         publisher="Prentice Hall", published_year=2008, total_copies=3),
    dict(title="The Pragmatic Programmer", author="Andrew Hunt", isbn="9780201616224", category="Technology",
         publisher="Addison-Wesley", published_year=1999, total_copies=2),
]
PERSONAL_BOOK = dict(title="Atomic Habits", author="James Clear", isbn="9780735211292",
                     category="Self-help", total_copies=1)
GROUP_NAME = "Demo Book Club"
GROUP_BOOKS = [
    dict(title="Dune", author="Frank Herbert", isbn="9780441172719", category="Science Fiction", total_copies=2),
    dict(title="Neuromancer", author="William Gibson", isbn="9780441569595", category="Science Fiction",
         total_copies=1),
]


def _password() -> str:
    password = os.environ.get("DEMO_PASSWORD")
    if password is None:
        password = getpass.getpass("Demo password for all demo accounts: ")
        if password != getpass.getpass("Confirm demo password: "):
            sys.exit("Error: passwords do not match.")
    problem = password_problem(password)
    if problem:
        sys.exit(f"Error: {problem}")
    return password


def main() -> int:
    if not os.environ.get("DATABASE_URL"):
        print("Error: DATABASE_URL is not set.", file=sys.stderr)
        return 2
    try:
        pepper = load_pepper(os.environ)
    except ConfigError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 2
    password = _password()

    from database import SessionLocal
    from models.book import Book
    from models.group import Group, GroupMember
    from models.user import User

    db = SessionLocal()
    created = {"users": 0, "books": 0, "groups": 0, "members": 0}
    try:
        users = {}
        for email, name, role in ACCOUNTS:
            user = db.query(User).filter(User.email == email).first()
            if user is None:
                user = User(email=email, name=name, role=role, password_hash=hash_password(password, pepper=pepper))
                db.add(user)
                db.flush()
                created["users"] += 1
            users[email] = user
        del password

        def add_book(fields, **ownership):
            if db.query(Book).filter(Book.isbn == fields["isbn"]).first() is not None:
                return None                       # never touch an existing book
            book = Book(available_copies=fields["total_copies"], **fields, **ownership)
            db.add(book)
            db.flush()
            created["books"] += 1
            return book

        for fields in CATALOGUE_BOOKS:
            add_book(fields)
        add_book(PERSONAL_BOOK, owner_id=users["user1@example.com"].id)

        owner = users["user1@example.com"]
        group = db.query(Group).filter(Group.name == GROUP_NAME, Group.owner_id == owner.id).first()
        if group is None:
            group = Group(name=GROUP_NAME, owner_id=owner.id)
            db.add(group)
            db.flush()
            created["groups"] += 1
        for email, perms in (("user2@example.com", (True, True, True)), ("user3@example.com", (False, False, False))):
            uid = users[email].id
            if db.query(GroupMember).filter_by(group_id=group.id, user_id=uid).first() is None:
                db.add(GroupMember(group_id=group.id, user_id=uid, can_create=perms[0],
                                   can_update=perms[1], can_assign=perms[2]))
                created["members"] += 1
        add_book(GROUP_BOOKS[0], group_id=group.id, assigned_to_id=users["user2@example.com"].id)
        add_book(GROUP_BOOKS[1], group_id=group.id)

        log_event(db, "demo_data_seeded", actor_id=None, user_agent="scripts/seed_demo.py",
                  details={"created": created})
        db.flush()
        # Read ids now: objects expire after commit and the session is closed below.
        summary = [(users[email].id, users[email].role, email) for email, _, _ in ACCOUNTS]
        group_id = group.id
        db.commit()
    except Exception as exc:
        db.rollback()
        print(f"Error: seeding failed, nothing was saved ({type(exc).__name__}).", file=sys.stderr)
        return 1
    finally:
        db.close()

    print(f"Created: {created}")
    print(f"{'id':>4}  {'role':<6} email")
    for user_id, role, email in summary:
        print(f"{user_id:>4}  {role:<6} {email}")
    print(f"Group '{GROUP_NAME}' id={group_id}: owner user1, user2 = create/edit/assign, user3 = view only")
    return 0


if __name__ == "__main__":
    sys.exit(main())
