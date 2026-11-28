"""Add user_sessions and refresh_tokens tables.

Additive only: creates the two new tables, their constraints and indexes.
The existing books, users and audit_logs tables are not touched in
upgrade() or downgrade().

Revision ID: 0003
Revises: 0002
Create Date: 2026-11-25
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

# revision identifiers, used by Alembic.
revision: str = "0003"
down_revision: Union[str, Sequence[str], None] = "0002"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

# Frozen copy of models.session.REVOKE_REASONS at the time of this migration.
_REVOKE_REASONS = (
    "logout", "user_revoked", "reuse_detected", "session_limit",
    "banned", "password_change", "admin",
)
_REASONS_SQL = ", ".join(f"'{r}'" for r in _REVOKE_REASONS)

# Tables created here that only the FastAPI backend may access.
_PRIVATE_TABLES = ("user_sessions", "refresh_tokens")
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
        "user_sessions",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("last_used_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("revoked_reason", sa.String(length=30), nullable=True),
        sa.Column("created_ip", sa.String(length=45), nullable=True),
        sa.Column("last_ip", sa.String(length=45), nullable=True),
        sa.Column("user_agent", sa.String(length=512), nullable=True),
        sa.PrimaryKeyConstraint("id"),
        sa.ForeignKeyConstraint(
            ["user_id"], ["users.id"],
            name="fk_user_sessions_user_id_users", ondelete="CASCADE",
        ),
        sa.CheckConstraint(
            f"revoked_reason IS NULL OR revoked_reason IN ({_REASONS_SQL})",
            name="ck_user_sessions_revoked_reason",
        ),
        sa.CheckConstraint(
            "(revoked_at IS NULL) = (revoked_reason IS NULL)",
            name="ck_user_sessions_revocation_consistent",
        ),
        sa.CheckConstraint("expires_at > created_at", name="ck_user_sessions_expiry_after_creation"),
    )
    op.create_index(
        "ix_user_sessions_user_id_revoked_at", "user_sessions", ["user_id", "revoked_at"], unique=False
    )

    op.create_table(
        "refresh_tokens",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("session_id", sa.Integer(), nullable=False),
        sa.Column("token_hash", sa.String(length=64), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("rotated_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("replaced_by_id", sa.Integer(), nullable=True),
        sa.PrimaryKeyConstraint("id"),
        sa.ForeignKeyConstraint(
            ["session_id"], ["user_sessions.id"],
            name="fk_refresh_tokens_session_id_user_sessions", ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["replaced_by_id"], ["refresh_tokens.id"],
            name="fk_refresh_tokens_replaced_by_id_refresh_tokens", ondelete="SET NULL",
        ),
        sa.UniqueConstraint("token_hash", name="uq_refresh_tokens_token_hash"),
        sa.CheckConstraint("length(token_hash) = 64", name="ck_refresh_tokens_token_hash_length"),
        sa.CheckConstraint("expires_at > created_at", name="ck_refresh_tokens_expiry_after_creation"),
        sa.CheckConstraint(
            "replaced_by_id IS NULL OR replaced_by_id <> id",
            name="ck_refresh_tokens_not_self_replaced",
        ),
        sa.CheckConstraint(
            "replaced_by_id IS NULL OR rotated_at IS NOT NULL",
            name="ck_refresh_tokens_replaced_requires_rotated",
        ),
    )
    op.create_index("ix_refresh_tokens_session_id", "refresh_tokens", ["session_id"], unique=False)
    op.create_index("ix_refresh_tokens_replaced_by_id", "refresh_tokens", ["replaced_by_id"], unique=False)

    _lock_down_data_api(_PRIVATE_TABLES)


def downgrade() -> None:
    op.drop_index("ix_refresh_tokens_replaced_by_id", table_name="refresh_tokens")
    op.drop_index("ix_refresh_tokens_session_id", table_name="refresh_tokens")
    op.drop_table("refresh_tokens")
    op.drop_index("ix_user_sessions_user_id_revoked_at", table_name="user_sessions")
    op.drop_table("user_sessions")
