"""Tests that the interactive API docs are served under /api (required on Vercel)."""

from fastapi.testclient import TestClient

from main import app

client = TestClient(app)


def test_swagger_docs_served_at_api_docs():
    res = client.get("/api/docs")
    assert res.status_code == 200
    assert "text/html" in res.headers["content-type"]
    assert "/api/openapi.json" in res.text


def test_openapi_schema_served_under_api():
    res = client.get("/api/openapi.json")
    assert res.status_code == 200
    paths = res.json()["paths"]
    for path in ("/api/books", "/api/books/stats", "/api/books/{book_id}",
                 "/api/health", "/api/hello"):
        assert path in paths


def test_old_root_docs_urls_removed():
    assert client.get("/docs").status_code == 404
    assert client.get("/openapi.json").status_code == 404
