"""Live Book CRUD smoke tests against Supabase (opt-in; see conftest.py).

Everything happens inside a transaction that is rolled back, so no book is
ever saved. Existing books are fingerprinted before and after each test.
"""

import pytest

pytestmark = pytest.mark.supabase

EXPECTED_BOOKS_COLUMNS = [
    ("id", "integer", None, "NO"),
    ("title", "character varying", 200, "NO"),
    ("author", "character varying", 100, "NO"),
    ("isbn", "character varying", 13, "NO"),
    ("category", "character varying", 50, "NO"),
    ("publisher", "character varying", 100, "YES"),
    ("published_year", "integer", None, "YES"),
    ("total_copies", "integer", None, "NO"),
    ("available_copies", "integer", None, "NO"),
    ("description", "text", None, "YES"),
    ("created_at", "timestamp without time zone", None, "NO"),
    # added by migration 0005 (sharing and moderation)
    ("owner_id", "integer", None, "YES"),
    ("group_id", "integer", None, "YES"),
    ("assigned_to_id", "integer", None, "YES"),
    ("is_hidden", "boolean", None, "NO"),
    ("hidden_reason", "character varying", 500, "YES"),
]


def test_books_schema_matches_baseline(live_engine, require_tables):
    """Read-only: the live books table matches migrations 0001 + 0005."""
    require_tables("books")
    with live_engine.connect() as conn:
        trans = conn.begin()
        conn.exec_driver_sql("SET TRANSACTION READ ONLY")
        cols = [tuple(r) for r in conn.exec_driver_sql(
            """select column_name, data_type, character_maximum_length, is_nullable
               from information_schema.columns
               where table_schema = 'public' and table_name = 'books' order by ordinal_position""")]
        constraints = {r[0] for r in conn.exec_driver_sql(
            "select conname from pg_constraint where conrelid = 'public.books'::regclass")}
        indexes = {r[0] for r in conn.exec_driver_sql(
            "select indexname from pg_indexes where schemaname = 'public' and tablename = 'books'")}
        trans.rollback()
    assert cols == EXPECTED_BOOKS_COLUMNS
    assert {"books_pkey", "uq_books_isbn"} <= constraints
    assert "ix_books_id" in indexes


def test_book_crud_rolled_back(live_client, require_tables, created, test_isbn, test_title):
    require_tables("books")
    isbn = test_isbn()
    payload = {"title": test_title, "author": "LibTrack Test",
               "isbn": isbn, "category": "Test", "total_copies": 2}

    res = live_client.post("/api/books", json=payload)
    assert res.status_code == 201, res.text
    book = res.json()
    created.append(("books", book["id"], isbn))

    assert live_client.get(f"/api/books/{book['id']}").json()["isbn"] == isbn
    assert any(b["isbn"] == isbn for b in live_client.get("/api/books", params={"search": isbn}).json())

    res = live_client.put(f"/api/books/{book['id']}", json={"available_copies": 1})
    assert res.status_code == 200 and res.json()["available_copies"] == 1

    assert live_client.delete(f"/api/books/{book['id']}").status_code == 204
    assert live_client.get(f"/api/books/{book['id']}").status_code == 404


def test_uncommitted_book_invisible_to_other_connections(live_client, live_engine, require_tables,
                                                         created, test_isbn, test_title):
    require_tables("books")
    isbn = test_isbn()
    res = live_client.post("/api/books", json={"title": test_title, "author": "LibTrack Test",
                                               "isbn": isbn, "category": "Test", "total_copies": 1})
    assert res.status_code == 201
    created.append(("books", res.json()["id"], isbn))

    with live_engine.connect() as other:        # e.g. the production site
        trans = other.begin()
        other.exec_driver_sql("SET TRANSACTION READ ONLY")
        seen = other.exec_driver_sql("select count(*) from books where isbn = %(i)s", {"i": isbn}).scalar()
        trans.rollback()
    assert seen == 0


def test_duplicate_isbn_conflict_rolled_back(live_client, require_tables, created, test_isbn, test_title):
    require_tables("books")
    isbn = test_isbn()
    body = {"title": test_title, "author": "LibTrack Test",
            "isbn": isbn, "category": "Test", "total_copies": 1}
    first = live_client.post("/api/books", json=body)
    assert first.status_code == 201
    created.append(("books", first.json()["id"], isbn))
    assert live_client.post("/api/books", json=body).status_code == 409
