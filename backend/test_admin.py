"""Admin dashboard API: access, user management, moderation, audit, security, CSV."""

import csv
import io

import pytest

from conftest import DEFAULT_PASSWORD
from models.audit_log import AuditLog

ADMIN, ADMIN2, USER = "admin@example.com", "admin2@example.com", "user@example.com"


@pytest.fixture()
def people(create_user):
    return {ADMIN: create_user(email=ADMIN, name="Admin", role="admin"),
            ADMIN2: create_user(email=ADMIN2, name="Admin Two", role="admin"),
            USER: create_user(email=USER, name="User")}


@pytest.fixture()
def h(client, people):
    def _h(email):
        res = client.post("/api/auth/login", json={"email": email, "password": DEFAULT_PASSWORD})
        assert res.status_code == 200, res.text
        return {"Authorization": f"Bearer {res.json()['access_token']}"}
    return _h


ADMIN_GETS = ["/api/admin/stats", "/api/admin/users", "/api/admin/users/1", "/api/admin/books",
              "/api/admin/audit-logs", "/api/admin/security", "/api/admin/export/users.csv",
              "/api/admin/export/books.csv", "/api/admin/export/audit-logs.csv"]


@pytest.mark.parametrize("path", ADMIN_GETS)
def test_admin_routes_refuse_normal_users(client, h, path):
    assert client.get(path, headers=h(USER)).status_code == 403
    assert client.get(path).status_code == 401


def test_stats(client, h):
    body = client.get("/api/admin/stats", headers=h(ADMIN)).json()
    assert body["total_users"] == 3 and body["admins"] == 2 and body["new_users_7d"] == 3
    assert {"banned_users", "total_books", "total_groups", "new_groups_7d", "active_sessions"} <= set(body)


def test_user_list_search_filter_paginate(client, h):
    hh = h(ADMIN)
    assert client.get("/api/admin/users", params={"q": "two"}, headers=hh).json()["total"] == 1
    assert client.get("/api/admin/users", params={"role": "admin"}, headers=hh).json()["total"] == 2
    page = client.get("/api/admin/users", params={"limit": 2, "offset": 2}, headers=hh).json()
    assert page["total"] == 3 and len(page["items"]) == 1
    assert "password_hash" not in str(page)


def test_user_detail(client, h, people):
    user_h = h(USER)
    client.post("/api/books", json={"title": "T", "author": "A", "isbn": "9780000000011", "category": "C",
                                    "total_copies": 1}, headers=user_h)
    client.post("/api/groups", json={"name": "G"}, headers=user_h)
    body = client.get(f"/api/admin/users/{people[USER].id}", headers=h(ADMIN)).json()
    assert len(body["books"]) == 1 and body["groups"][0]["role"] == "owner"
    assert len(body["sessions"]) >= 1 and any(a["action"] == "login_success" for a in body["activity"])


def test_ban_requires_reason_and_takes_effect_immediately(client, db_session, h, people):
    user_h = h(USER)
    url = f"/api/admin/users/{people[USER].id}/ban"
    assert client.post(url, json={"reason": "  "}, headers=h(ADMIN)).status_code == 422
    res = client.post(url, json={"reason": "Spam"}, headers=h(ADMIN))
    assert res.status_code == 200 and res.json()["is_banned"] and res.json()["ban_reason"] == "Spam"
    assert client.get("/api/users/me", headers=user_h).status_code == 403
    assert db_session.query(AuditLog).filter_by(action="user_banned").count() == 1


def test_cannot_ban_self_or_other_admin(client, h, people):
    hh = h(ADMIN)
    assert client.post(f"/api/admin/users/{people[ADMIN].id}/ban", json={"reason": "x"}, headers=hh).status_code == 403
    assert client.post(f"/api/admin/users/{people[ADMIN2].id}/ban", json={"reason": "x"}, headers=hh).status_code == 403


def test_unban(client, h, people):
    hh = h(ADMIN)
    client.post(f"/api/admin/users/{people[USER].id}/ban", json={"reason": "Spam"}, headers=hh)
    res = client.post(f"/api/admin/users/{people[USER].id}/unban", json={"reason": "Appeal accepted"}, headers=hh)
    assert res.status_code == 200 and not res.json()["is_banned"]
    assert client.post(f"/api/admin/users/{people[USER].id}/unban", json={"reason": "x"}, headers=hh).status_code == 409


def test_bulk_ban_reports_each_user(client, h, people):
    res = client.post("/api/admin/users/bulk", headers=h(ADMIN), json={
        "action": "ban", "reason": "Cleanup", "user_ids": [people[USER].id, people[ADMIN2].id, 9999]})
    body = res.json()
    assert res.status_code == 200 and body["succeeded"] == 1 and body["failed"] == 2


def test_role_change_rules(client, db_session, h, people):
    hh = h(ADMIN)
    assert client.patch(f"/api/admin/users/{people[ADMIN].id}/role", json={"role": "user"},
                        headers=hh).status_code == 403
    res = client.patch(f"/api/admin/users/{people[USER].id}/role", json={"role": "admin"}, headers=hh)
    assert res.status_code == 200 and res.json()["role"] == "admin"
    assert client.patch(f"/api/admin/users/{people[USER].id}/role", json={"role": "owner"},
                        headers=hh).status_code == 422
    assert db_session.query(AuditLog).filter_by(action="role_changed").count() == 1


def test_revoke_user_sessions(client, h, people):
    user_h = h(USER)
    res = client.post(f"/api/admin/users/{people[USER].id}/sessions/revoke", headers=h(ADMIN))
    assert res.status_code == 200 and res.json()["revoked"] >= 1
    assert client.get("/api/users/me", headers=user_h).status_code == 401


def test_hide_and_unhide_book(client, h):
    user_h, hh = h(USER), h(ADMIN)
    book = client.post("/api/books", json={"title": "T", "author": "A", "isbn": "9780000000012", "category": "C",
                                           "total_copies": 1}, headers=hh).json()       # catalogue book
    assert client.post(f"/api/admin/books/{book['id']}/hide", json={"reason": "Spam"}, headers=hh).status_code == 200
    assert client.get(f"/api/books/{book['id']}", headers=user_h).status_code == 404
    assert client.post(f"/api/admin/books/{book['id']}/unhide", json={"reason": "OK"}, headers=hh).status_code == 200
    assert client.get(f"/api/books/{book['id']}", headers=user_h).status_code == 200


def test_audit_log_filters(client, h):
    hh = h(ADMIN)
    client.post("/api/auth/login", json={"email": USER, "password": "Wr0ng-password"})
    page = client.get("/api/admin/audit-logs", params={"action": "login_failure"}, headers=hh).json()
    assert page["total"] == 1 and page["items"][0]["details"]["email"] == USER


def test_security_overview(client, h):
    client.post("/api/auth/login", json={"email": USER, "password": "Wr0ng-password"})
    body = client.get("/api/admin/security", headers=h(ADMIN)).json()
    assert body["failed_logins"] == 1 and body["by_account"][0]["key"] == USER


def test_csv_exports_are_audited_and_formula_safe(client, db_session, h, create_user):
    create_user(email="formula@example.com", name="=HYPERLINK(\"evil\")")
    res = client.get("/api/admin/export/users.csv", headers=h(ADMIN))
    assert res.status_code == 200 and res.headers["content-type"].startswith("text/csv")
    rows = list(csv.reader(io.StringIO(res.text)))
    assert rows[0][:3] == ["id", "email", "name"]
    assert any(r[2].startswith("'=") for r in rows[1:])
    assert "password" not in rows[0] and "argon2" not in res.text
    assert db_session.query(AuditLog).filter_by(action="export").count() == 1


def test_export_respects_filters(client, h):
    res = client.get("/api/admin/export/users.csv", params={"role": "admin"}, headers=h(ADMIN))
    assert len(list(csv.reader(io.StringIO(res.text)))) == 1 + 2
