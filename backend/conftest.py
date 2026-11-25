"""pytest configuration shared by every test module.

Loaded by pytest BEFORE any test module is imported, so the app always uses
an in-memory SQLite database during tests and can never pick up the real
Supabase DATABASE_URL from backend/.env (load_dotenv does not override
variables that are already set).
"""

import os

os.environ["TESTING"] = "1"
os.environ["DATABASE_URL"] = "sqlite:///:memory:"
