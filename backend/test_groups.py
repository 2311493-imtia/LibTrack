"""Shared groups and book access (books are the shared main resource).

Uses the existing guarded test client (see conftest.py)."""

import pytest

from conftest import DEFAULT_PASSWORD
from models.audit_log import AuditLog
from models.book import Book

OWNER, MEMBER, OUTSIDER, ADMIN = "owner@example.com", "member@example.com", "outsider@example.com", "admin@example.com"
_isbn_counter = iter(range(1000, 10**6))


def book_body(**extra):
    return {"title": "Dune", "author": "Frank Herbert", "isbn": f"978{next(_isbn_counter):010d}",
            "category": "SF", "total_copies": 2, **extra}


@pytest.fixture()
def people(create_user):
    users = {e: create_user(email=e, name=e.split("@")[0].title()) for e in (OWNER, MEMBER, OUTSIDER)}
    users[ADMIN] = create_user(email=ADMIN, name="Admin", role="admin")
    return users


@pytest.fixture()
def login(client):
    def _login(email):
        res = client.post("/api/auth/login", json={"email": email, "password": DEFAULT_PASSWORD})
        assert res.status_code == 200, res.text
        return {"Authorization": f"Bearer {res.json()['access_token']}"}
    return _login


@pytest.fixture()
def group(client, people, login):
    """A group owned by OWNER with MEMBER added (default permissions)."""
    owner_h = login(OWNER)
    g = client.post("/api/groups", json={"name": "Book Club"}, headers=owner_h).json()
    res = client.post(f"/api/groups/{g['id']}/members", json={"email": MEMBER}, headers=owner_h)
    assert res.status_code == 201, res.text
    return {"id": g["id"], "owner": owner_h, "member": login(MEMBER), "outsider": login(OUTSIDER),
            "admin": login(ADMIN)}


def add_group_book(client, group, who="member", **extra):
    return client.post("/api/books", json=book_body(group_id=group["id"], **extra), headers=group[who])


# =============================================================================
# Groups: creation, listing, owner-only actions, isolation
# =============================================================================

def test_create_group_makes_creator_owner(client, people, login):
    res = client.post("/api/groups", json={"name": "  Team A  "}, headers=login(OWNER))
    assert res.status_code == 201
    body = res.json()
    assert body["name"] == "Team A" and body["owner"]["email"] == OWNER and body["created_at"]
    assert body["my_permissions"]["is_owner"] is True and body["members"] == []


@pytest.mark.parametrize("payload", [{"name": ""}, {"name": "   "}, {"name": "x" * 101}, {}, {"name": "A", "owner_id": 9}])
def test_create_group_validation(client, people, login, payload):
    assert client.post("/api/groups", json=payload, headers=login(OWNER)).status_code == 422


def test_groups_require_login(client):
    assert client.get("/api/groups").status_code == 401
    assert client.post("/api/groups", json={"name": "X"}).status_code == 401


def test_list_shows_only_my_groups(client, group):
    assert [g["id"] for g in client.get("/api/groups", headers=group["owner"]).json()] == [group["id"]]
    member_view = client.get("/api/groups", headers=group["member"]).json()
    assert len(member_view) == 1 and member_view[0]["is_owner"] is False and member_view[0]["member_count"] == 2
    assert client.get("/api/groups", headers=group["outsider"]).json() == []


@pytest.mark.parametrize("method, path, body", [
    ("get", "", None), ("patch", "", {"name": "Hijack"}), ("delete", "", None),
    ("get", "/books", None), ("post", "/members", {"email": OUTSIDER}),
])
def test_outsider_gets_404_on_group_routes(client, group, method, path, body):
    kwargs = {"headers": group["outsider"], **({"json": body} if body is not None else {})}
    assert getattr(client, method)(f"/api/groups/{group['id']}{path}", **kwargs).status_code == 404


@pytest.mark.parametrize("method, path, body", [
    ("patch", "", {"name": "Renamed"}), ("delete", "", None),
    ("post", "/members", {"email": OUTSIDER}),
    ("patch", "/members/{member_id}", {"can_create": False}),
    ("delete", "/members/{member_id}", None),
])
def test_member_cannot_do_owner_actions(client, group, people, method, path, body):
    path = path.format(member_id=people[MEMBER].id)
    kwargs = {"headers": group["member"], **({"json": body} if body is not None else {})}
    assert getattr(client, method)(f"/api/groups/{group['id']}{path}", **kwargs).status_code == 403


def test_add_member_errors(client, group):
    url = f"/api/groups/{group['id']}/members"
    assert client.post(url, json={"email": "nobody@example.com"}, headers=group["owner"]).status_code == 404
    assert client.post(url, json={"email": OWNER}, headers=group["owner"]).status_code == 400
    assert client.post(url, json={"email": MEMBER}, headers=group["owner"]).status_code == 409


# =============================================================================
# Group books: create / edit / assign with per-member permissions
# =============================================================================

def test_member_creates_group_book_visible_to_members_only(client, group):
    res = add_group_book(client, group)
    assert res.status_code == 201
    book = res.json()
    assert book["group_id"] == group["id"] and book["owner_id"] is None
    listed = client.get(f"/api/groups/{group['id']}/books", headers=group["owner"]).json()
    assert [b["id"] for b in listed] == [book["id"]]
    assert client.get(f"/api/books/{book['id']}", headers=group["member"]).status_code == 200
    assert client.get(f"/api/books/{book['id']}", headers=group["outsider"]).status_code == 404
    assert all(b["id"] != book["id"] for b in client.get("/api/books", headers=group["outsider"]).json())


def test_member_edits_and_assigns_group_book(client, group, people):
    book = add_group_book(client, group).json()
    url = f"/api/books/{book['id']}"
    assert client.put(url, json={"title": "Dune Messiah"}, headers=group["member"]).json()["title"] == "Dune Messiah"
    res = client.put(url, json={"assigned_to_id": people[OWNER].id}, headers=group["member"])
    assert res.status_code == 200 and res.json()["assigned_to_id"] == people[OWNER].id
    res = client.put(url, json={"assigned_to_id": None}, headers=group["member"])      # unassign
    assert res.status_code == 200 and res.json()["assigned_to_id"] is None


@pytest.mark.parametrize("flag, attempt", [
    ("can_create", lambda c, g, b, p: add_group_book(c, g)),
    ("can_update", lambda c, g, b, p: c.put(f"/api/books/{b}", json={"title": "x"}, headers=g["member"])),
    ("can_assign", lambda c, g, b, p: c.put(f"/api/books/{b}", json={"assigned_to_id": p[MEMBER].id},
                                            headers=g["member"])),
])
def test_member_permission_flags_enforced(client, group, people, flag, attempt):
    book_id = add_group_book(client, group, who="owner").json()["id"]
    client.patch(f"/api/groups/{group['id']}/members/{people[MEMBER].id}", json={flag: False},
                 headers=group["owner"])
    assert attempt(client, group, book_id, people).status_code == 403


def test_outsider_cannot_create_or_change_group_books(client, group, people):
    assert add_group_book(client, group, who="outsider").status_code == 404
    book = add_group_book(client, group).json()
    assert client.put(f"/api/books/{book['id']}", json={"title": "x"}, headers=group["outsider"]).status_code == 404
    assert client.delete(f"/api/books/{book['id']}", headers=group["outsider"]).status_code == 404


def test_assignee_must_be_group_member(client, group, people):
    assert add_group_book(client, group, assigned_to_id=people[OUTSIDER].id).status_code == 422
    book = add_group_book(client, group).json()
    res = client.put(f"/api/books/{book['id']}", json={"assigned_to_id": people[OUTSIDER].id},
                     headers=group["owner"])
    assert res.status_code == 422


def test_group_book_delete_owner_only(client, group):
    book = add_group_book(client, group).json()
    assert client.delete(f"/api/books/{book['id']}", headers=group["member"]).status_code == 403
    assert client.delete(f"/api/books/{book['id']}", headers=group["owner"]).status_code == 204


def test_permission_flags_returned_per_book(client, group, people):
    book = add_group_book(client, group).json()
    member_view = client.get(f"/api/books/{book['id']}", headers=group["member"]).json()
    assert (member_view["can_edit"], member_view["can_delete"], member_view["can_assign"]) == (True, False, True)
    owner_view = client.get(f"/api/books/{book['id']}", headers=group["owner"]).json()
    assert (owner_view["can_edit"], owner_view["can_delete"], owner_view["can_assign"]) == (True, True, True)


def test_removed_member_loses_access_and_assignments(client, db_session, group, people):
    book = add_group_book(client, group, who="owner", assigned_to_id=people[MEMBER].id).json()
    assert client.delete(f"/api/groups/{group['id']}/members/{people[MEMBER].id}",
                         headers=group["owner"]).status_code == 204
    assert client.get(f"/api/books/{book['id']}", headers=group["member"]).status_code == 404
    db_session.expire_all()
    assert db_session.get(Book, book["id"]).assigned_to_id is None


def test_deleting_group_keeps_books_as_owners_personal_books(client, db_session, group, people):
    book = add_group_book(client, group).json()
    assert client.delete(f"/api/groups/{group['id']}", headers=group["owner"]).status_code == 204
    db_session.expire_all()
    kept = db_session.get(Book, book["id"])
    assert kept is not None and kept.group_id is None and kept.owner_id == people[OWNER].id
    assert client.get(f"/api/books/{book['id']}", headers=group["member"]).status_code == 404
    assert db_session.query(AuditLog).filter_by(action="group_deleted").count() == 1


# =============================================================================
# Personal and catalogue books
# =============================================================================

def test_personal_books_are_private(client, people, login):
    owner_h, other_h = login(OWNER), login(OUTSIDER)
    book = client.post("/api/books", json=book_body(), headers=owner_h).json()
    assert book["owner_id"] == people[OWNER].id and book["group_id"] is None
    assert client.get(f"/api/books/{book['id']}", headers=other_h).status_code == 404
    assert client.put(f"/api/books/{book['id']}", json={"title": "x"}, headers=other_h).status_code == 404
    assert client.delete(f"/api/books/{book['id']}", headers=other_h).status_code == 404
    assert client.put(f"/api/books/{book['id']}", json={"title": "Mine"}, headers=owner_h).status_code == 200


def test_personal_book_cannot_be_assigned(client, people, login):
    h = login(OWNER)
    assert client.post("/api/books", json=book_body(assigned_to_id=people[OWNER].id), headers=h).status_code == 422


def test_catalogue_books_read_only_for_users(client, db_session, people, login):
    legacy = Book(title="Old", author="A", isbn="9780000000002", category="C", total_copies=1, available_copies=1)
    db_session.add(legacy)
    db_session.commit()                                   # like a pre-existing book: no owner, no group
    h = login(OUTSIDER)
    assert client.get(f"/api/books/{legacy.id}", headers=h).status_code == 200
    assert client.put(f"/api/books/{legacy.id}", json={"title": "x"}, headers=h).status_code == 403
    assert client.delete(f"/api/books/{legacy.id}", headers=h).status_code == 403


def test_books_require_login(client):
    assert client.get("/api/books").status_code == 401
    assert client.post("/api/books", json=book_body()).status_code == 401
    assert client.get("/api/books/stats").status_code == 401


# =============================================================================
# Admins
# =============================================================================

def test_admin_manages_any_book(client, group, people, login):
    personal = client.post("/api/books", json=book_body(), headers=login(OUTSIDER)).json()
    group_book = add_group_book(client, group).json()
    for book in (personal, group_book):
        assert client.get(f"/api/books/{book['id']}", headers=group["admin"]).status_code == 200
        assert client.put(f"/api/books/{book['id']}", json={"title": "Moderated"},
                          headers=group["admin"]).status_code == 200
    assert client.delete(f"/api/books/{personal['id']}", headers=group["admin"]).status_code == 204


def test_admin_created_book_goes_to_catalogue(client, people, login):
    book = client.post("/api/books", json=book_body(), headers=login(ADMIN)).json()
    assert book["owner_id"] is None and book["group_id"] is None
    assert client.get(f"/api/books/{book['id']}", headers=login(OUTSIDER)).status_code == 200


def test_book_deletion_is_audited(client, people, login, db_session):
    h = login(OWNER)
    book = client.post("/api/books", json=book_body(), headers=h).json()
    client.delete(f"/api/books/{book['id']}", headers=h)
    entry = db_session.query(AuditLog).filter_by(action="book_deleted").one()
    assert entry.target_id == str(book["id"]) and entry.details["isbn"] == book["isbn"]
