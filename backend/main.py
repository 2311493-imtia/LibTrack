"""LibTrack FastAPI application entrypoint (Vercel: main:app).

Database setup lives in database.py, models in models/, schemas in schemas/
and routes in routers/. Schema changes are managed by Alembic (alembic/),
so the app no longer creates tables on startup.
"""

from fastapi import FastAPI
from fastapi.encoders import jsonable_encoder
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from sqlalchemy.exc import IntegrityError

from core.config import get_settings
from core.security import is_sensitive_key, redact
from database import Base, engine, get_db, SessionLocal  # noqa: F401  (re-exported for tests)
from models import Book  # noqa: F401  (registers models on Base.metadata)
from routers import auth, books, users

# Validate security settings at import time so a misconfigured deployment
# fails fast instead of running without secrets.
get_settings()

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


# Routes whose request bodies carry credentials: validation errors there never
# echo the submitted input at all (even malformed bodies such as a bare string).
CREDENTIAL_ROUTE_PREFIXES = ("/api/auth", "/api/users")


def _safe_validation_errors(errors, path: str = ""):
    """Never echo passwords back.

    - On credential routes, drop the echoed input entirely.
    - Elsewhere, redact the input of any error that concerns a sensitive field
      and sensitive keys inside echoed bodies.
    Errors for non-sensitive fields (e.g. books) are returned unchanged.
    """
    drop_input = path.startswith(CREDENTIAL_ROUTE_PREFIXES)
    safe = []
    for err in errors:
        err = dict(err)
        if "input" in err:
            if drop_input:
                del err["input"]
            elif any(is_sensitive_key(part) for part in err.get("loc", ())):
                err["input"] = "[redacted]"
            else:
                err["input"] = redact(err["input"])
        safe.append(err)
    return jsonable_encoder(safe)


@app.exception_handler(RequestValidationError)
async def validation_exception_handler(request, exc):
    return JSONResponse(
        status_code=422,
        content={
            "detail": "Validation error",
            "errors": _safe_validation_errors(exc.errors(), request.url.path),
        },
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
app.include_router(auth.router)
app.include_router(users.router)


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
