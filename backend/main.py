"""LibTrack FastAPI application entrypoint (Vercel: main:app).

Database setup lives in database.py, models in models/, schemas in schemas/
and routes in routers/. Schema changes are managed by Alembic (alembic/),
so the app no longer creates tables on startup.
"""

import logging

from fastapi import FastAPI, Request
from fastapi.encoders import jsonable_encoder
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy.exc import IntegrityError

from core.config import get_settings
from core.security import is_sensitive_key, redact
from database import Base, engine, get_db, SessionLocal  # noqa: F401  (re-exported for tests)
from models import Book  # noqa: F401  (registers models on Base.metadata)
from routers import admin, auth, books, groups, sessions, users

# Validate security settings at import time so a misconfigured deployment
# fails fast instead of running without secrets.
settings = get_settings()
logger = logging.getLogger("libtrack")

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
# Security middleware
# ---------------------------------------------------------------------------
# CORS: the frontend is served from the same origin (Vercel rewrites and the
# Vite dev proxy), so no cross-origin access is needed. Only origins listed
# explicitly in CORS_ORIGINS are ever allowed; never "*".
if settings.cors_origins:
    app.add_middleware(
        CORSMiddleware,
        allow_origins=list(settings.cors_origins),
        allow_credentials=True,
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE"],
        allow_headers=["Authorization", "Content-Type"],
    )

DOCS_PATHS = ("/api/docs", "/api/redoc", "/api/openapi.json")


@app.middleware("http")
async def security_headers(request: Request, call_next):
    response = await call_next(request)
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    response.headers.setdefault("X-Frame-Options", "DENY")
    response.headers.setdefault("Referrer-Policy", "no-referrer")
    response.headers.setdefault("Strict-Transport-Security", "max-age=31536000; includeSubDomains")
    response.headers.setdefault("Permissions-Policy", "camera=(), microphone=(), geolocation=()")
    if not request.url.path.startswith(DOCS_PATHS):      # Swagger/ReDoc need their own scripts
        response.headers.setdefault("Content-Security-Policy", "default-src 'none'; frame-ancestors 'none'")
    return response


# ---------------------------------------------------------------------------
# Exception handlers
# ---------------------------------------------------------------------------


# Routes whose request bodies carry credentials: validation errors there never
# echo the submitted input at all (even malformed bodies such as a bare string).
CREDENTIAL_ROUTE_PREFIXES = ("/api/auth", "/api/users", "/api/sessions")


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


@app.exception_handler(Exception)
async def unexpected_exception_handler(request, exc):
    # Never return stack traces or internal details; log them server-side only.
    logger.exception("Unhandled error on %s %s", request.method, request.url.path)
    return JSONResponse(status_code=500, content={"detail": "Internal server error"})


# ---------------------------------------------------------------------------
# Routers
# ---------------------------------------------------------------------------
app.include_router(books.router)
app.include_router(auth.router)
app.include_router(users.router)
app.include_router(sessions.router)
app.include_router(groups.router)
app.include_router(admin.router)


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
