"""Block Supabase's Data API from books and alembic_version (PostgreSQL only).

books now holds personal and group books, so it must not be readable through
Supabase's public REST API (anon/authenticated roles), which would bypass the
FastAPI permission rules. alembic_version must not be writable through it either
(it records the schema version). Same lockdown as migrations 0002-0004:
  * enable Row Level Security with NO policies (API roles see nothing);
  * revoke the anon/authenticated roles' privileges on the table and its id sequence.
No data is read or changed. The FastAPI backend connects as the table owner,
which RLS does not apply to, so the app keeps working. Skipped on non-PostgreSQL.

Revision ID: 0006
Revises: 0005
Create Date: 2026-11-25
"""
from typing import Sequence, Union

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0006"
down_revision: Union[str, Sequence[str], None] = "0005"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    if op.get_context().dialect.name != "postgresql":
        return
    op.execute("ALTER TABLE public.books ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE public.alembic_version ENABLE ROW LEVEL SECURITY")
    op.execute("""
DO $$
DECLARE
    r text;
    s text;
BEGIN
    FOREACH r IN ARRAY ARRAY['anon', 'authenticated'] LOOP
        IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = r) THEN
            EXECUTE format('REVOKE ALL ON TABLE public.books FROM %I', r);
            EXECUTE format('REVOKE ALL ON TABLE public.alembic_version FROM %I', r);
            s := pg_get_serial_sequence('public.books', 'id');
            IF s IS NOT NULL THEN
                EXECUTE format('REVOKE ALL ON SEQUENCE %s FROM %I', s, r);
            END IF;
        END IF;
    END LOOP;
END
$$;
""")


def downgrade() -> None:
    # Re-opening the table to the Data API is a deliberate manual decision; only
    # RLS is switched off here (grants are not restored automatically).
    if op.get_context().dialect.name != "postgresql":
        return
    op.execute("ALTER TABLE public.alembic_version DISABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE public.books DISABLE ROW LEVEL SECURITY")
