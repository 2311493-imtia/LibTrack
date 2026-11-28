"""Add users and audit_logs tables.

Only creates the two new tables and their indexes. The existing `books`
table is not touched in upgrade() or downgrade().

Revision ID: 0002
Revises: 0001
Create Date: 2026-11-25
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

# revision identifiers, used by Alembic.
revision: str = "0002"
down_revision: Union[str, Sequence[str], None] = "0001"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

# Tables created here that only the FastAPI backend may access.
_PRIVATE_TABLES = ("users", "audit_logs")
# Roles Supabase's Data API (PostgREST) uses for public/anonymous requests.
_DATA_API_ROLES = ("anon", "authenticated")


def _lock_down_data_api(tables) -> None:
    """Block Supabase's Data API from these tables (PostgreSQL only).

    Supabase exposes tables in the public schema through its REST API to the
    anon/authenticated roles. These tables are used only by the FastAPI
    backend, so:
      * Row Level Security is enabled with NO policies -> API roles see nothing;
      * the API roles' privileges on the tables and their id sequences are revoked
        (only if those roles exist, so plain PostgreSQL does not error).
    The backend connects as the table owner, which RLS does not apply to (RLS is
    not FORCEd), so FastAPI keeps working. Skipped on SQLite (tests).
    """
    if op.get_context().dialect.name != "postgresql":
        return
    for table in tables:
        op.execute(f"ALTER TABLE public.{table} ENABLE ROW LEVEL SECURITY")
    table_array = ", ".join(f"'{t}'" for t in tables)
    role_array = ", ".join(f"'{r}'" for r in _DATA_API_ROLES)
    op.execute(f"""
DO $$
DECLARE
    r text;
    t text;
    s text;
BEGIN
    FOREACH r IN ARRAY ARRAY[{role_array}] LOOP
        IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = r) THEN
            FOREACH t IN ARRAY ARRAY[{table_array}] LOOP
                EXECUTE format('REVOKE ALL ON TABLE public.%I FROM %I', t, r);
                s := pg_get_serial_sequence(format('public.%I', t), 'id');
                IF s IS NOT NULL THEN
                    EXECUTE format('REVOKE ALL ON SEQUENCE %s FROM %I', s, r);
                END IF;
            END LOOP;
        END IF;
    END LOOP;
END
$$;
""")


def upgrade() -> None:
    op.create_table(
        "users",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("email", sa.String(length=254), nullable=False),
        sa.Column("name", sa.String(length=100), nullable=False),
        sa.Column("password_hash", sa.String(length=255), nullable=False),
        sa.Column("role", sa.String(length=10), server_default="user", nullable=False),
        sa.Column("is_banned", sa.Boolean(), server_default=sa.false(), nullable=False),
        sa.Column("ban_reason", sa.String(length=500), nullable=True),
        sa.Column("banned_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("failed_login_count", sa.Integer(), server_default="0", nullable=False),
        sa.Column("locked_until", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("email", name="uq_users_email"),
        sa.CheckConstraint("role IN ('user', 'admin')", name="ck_users_role"),
    )
    op.create_index("ix_users_created_at", "users", ["created_at"], unique=False)

    op.create_table(
        "audit_logs",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("actor_id", sa.Integer(), nullable=True),
        sa.Column("action", sa.String(length=50), nullable=False),
        sa.Column("target_type", sa.String(length=50), nullable=True),
        sa.Column("target_id", sa.String(length=64), nullable=True),
        sa.Column("ip", sa.String(length=45), nullable=True),
        sa.Column("user_agent", sa.String(length=512), nullable=True),
        sa.Column("details", sa.JSON(), nullable=True),
        sa.PrimaryKeyConstraint("id"),
        sa.ForeignKeyConstraint(
            ["actor_id"], ["users.id"],
            name="fk_audit_logs_actor_id_users", ondelete="SET NULL",
        ),
    )
    op.create_index("ix_audit_logs_created_at", "audit_logs", ["created_at"], unique=False)
    op.create_index("ix_audit_logs_actor_id", "audit_logs", ["actor_id"], unique=False)
    op.create_index("ix_audit_logs_action", "audit_logs", ["action"], unique=False)

    _lock_down_data_api(_PRIVATE_TABLES)


def downgrade() -> None:
    op.drop_index("ix_audit_logs_action", table_name="audit_logs")
    op.drop_index("ix_audit_logs_actor_id", table_name="audit_logs")
    op.drop_index("ix_audit_logs_created_at", table_name="audit_logs")
    op.drop_table("audit_logs")
    op.drop_index("ix_users_created_at", table_name="users")
    op.drop_table("users")
