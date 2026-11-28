"""Database configuration: engine, session factory, declarative Base, get_db."""

import os

from dotenv import load_dotenv
from sqlalchemy import create_engine
from sqlalchemy.orm import declarative_base, sessionmaker
from sqlalchemy.pool import StaticPool

# ---------------------------------------------------------------------------
# Environment / Database configuration
# ---------------------------------------------------------------------------
# Load variables from backend/.env (never committed to Git).
# The .env file must contain:
#   DATABASE_URL=postgresql+psycopg://postgres:PASSWORD@db.xxxx.supabase.com:6543/postgres
#
# Test safety: with TESTING=1 the .env file is NOT loaded at all, so a test
# process can never pick up the real Supabase URL or secrets from it.
TESTING = os.getenv("TESTING") == "1"
if not TESTING:
    load_dotenv()

DATABASE_URL = os.getenv("DATABASE_URL")

if TESTING and DATABASE_URL and not DATABASE_URL.startswith("sqlite"):
    # Name only the backend, never the URL (it contains the password).
    raise RuntimeError(
        "TESTING=1 requires a SQLite DATABASE_URL; refusing to use "
        f"'{DATABASE_URL.split(':', 1)[0]}' during automated tests."
    )

if DATABASE_URL:
    # Real database (Supabase PostgreSQL via Session Pooler).
    SQLALCHEMY_DATABASE_URL = DATABASE_URL
elif TESTING:
    # SQLite in-memory is allowed ONLY for the automated test suite.
    SQLALCHEMY_DATABASE_URL = "sqlite:///:memory:"
else:
    raise RuntimeError(
        "DATABASE_URL is not set. Create a backend/.env file with your Supabase "
        "Session Pooler connection string, e.g.:\n"
        "  DATABASE_URL=postgresql+psycopg://postgres:YOUR_PASSWORD@db.xxxx.supabase.com:6543/postgres"
    )

# Engine creation
if SQLALCHEMY_DATABASE_URL.startswith("sqlite"):
    connect_args = {"check_same_thread": False}
    if ":memory:" in SQLALCHEMY_DATABASE_URL:
        # In-memory SQLite: a single shared connection so all sessions see the same DB.
        engine = create_engine(
            SQLALCHEMY_DATABASE_URL,
            connect_args=connect_args,
            poolclass=StaticPool,
        )
    else:
        engine = create_engine(
            SQLALCHEMY_DATABASE_URL,
            connect_args=connect_args,
            echo=False,
        )
else:
    # PostgreSQL / Supabase: connection pooling + pre-ping for reliability.
    # prepare_threshold=None turns off psycopg's server-side prepared statements,
    # which Supabase's transaction pooler (port 6543) does not support.
    engine = create_engine(
        SQLALCHEMY_DATABASE_URL,
        echo=False,
        pool_size=5,
        max_overflow=10,
        pool_pre_ping=True,
        connect_args={"prepare_threshold": None},
    )

SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)

Base = declarative_base()


# ---------------------------------------------------------------------------
# Dependency: Get DB session
# ---------------------------------------------------------------------------
def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
