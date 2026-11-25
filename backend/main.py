"""LibTrack FastAPI application entrypoint (Vercel: main:app).

Database setup lives in database.py, models in models/, schemas in schemas/
and routes in routers/. Schema changes are managed by Alembic (alembic/),
so the app no longer creates tables on startup.
"""

from fastapi import FastAPI
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from sqlalchemy.exc import IntegrityError

from database import Base, engine, get_db, SessionLocal  # noqa: F401  (re-exported for tests)
from models import Book  # noqa: F401  (registers models on Base.metadata)
from routers import books

# ---------------------------------------------------------------------------
# FastAPI App setup
# ---------------------------------------------------------------------------
# Docs live under /api so they are reachable on Vercel, where only /api/*
# is routed to the backend.
app = FastAPI(
    title="LibTrack – Book Management",
    description="Library Management System – Midterm MVP",
    version="1.0.0",
    docs_url="/api/docs",
    openapi_url="/api/openapi.json",
    redoc_url="/api/redoc",
    swagger_ui_oauth2_redirect_url="/api/docs/oauth2-redirect",
)


# ---------------------------------------------------------------------------
# Exception handlers
# ---------------------------------------------------------------------------


@app.exception_handler(RequestValidationError)
async def validation_exception_handler(request, exc):
    return JSONResponse(
        status_code=422,
        content={"detail": "Validation error", "errors": exc.errors()},
    )


@app.exception_handler(IntegrityError)
async def integrity_exception_handler(request, exc):
    # Catch duplicate ISBN etc.
    return JSONResponse(
        status_code=409,
        content={"detail": "Conflict – likely duplicate ISBN"},
    )


# ---------------------------------------------------------------------------
# Routers
# ---------------------------------------------------------------------------
app.include_router(books.router)


# ---------------------------------------------------------------------------
# Health check (preserve existing endpoint)
# ---------------------------------------------------------------------------
@app.get("/api/health", response_model=dict)
def health() -> dict:
    return {"status": "ok"}


# ---------------------------------------------------------------------------
# Hello endpoint (preserve existing endpoint)
# ---------------------------------------------------------------------------
@app.get("/api/hello", response_model=dict)
def hello(name: str = "World") -> dict:
    return {"message": f"Hello, {name}!"}
