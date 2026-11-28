"""Add groups and group_members tables.

Additive only: creates the two new tables, their constraints and indexes.
Existing tables (books, users, audit_logs, user_sessions, refresh_tokens) are
not altered. Books are linked to groups later, in migration 0005.

Revision ID: 0004
Revises: 0003
Create Date: 2026-11-25
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

# revision identifiers, used by Alembic.
revision: str = "0004"
down_revision: Union[str, Sequence[str], None] = "0003"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

# Tables created here that only the FastAPI backend may access.
_PRIVATE_TABLES = ("groups", "group_members")
# Roles Supabase's Data API (PostgREST) uses for public/anonymous requests.
_DATA_API_ROLES = ("anon", "authenticated")


def _lock_down_data_api(tables) -> None:
    """Block Supabase's Data API from these tables (PostgreSQL only).

    Same as in 0002/0003: enable Row Level Security with NO policies and revoke
    the anon/authenticated roles' privileges (only if those roles exist). The
    backend connects as the table owner, which RLS does not apply to.
    Skipped on SQLite (tests).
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
        "groups",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("name", sa.String(length=100), nullable=False),
        sa.Column("owner_id", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.ForeignKeyConstraint(
            ["owner_id"], ["users.id"],
            name="fk_groups_owner_id_users", ondelete="CASCADE",
        ),
    )
    op.create_index("ix_groups_owner_id", "groups", ["owner_id"], unique=False)

    op.create_table(
        "group_members",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("group_id", sa.Integer(), nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("can_create", sa.Boolean(), server_default=sa.true(), nullable=False),
        sa.Column("can_update", sa.Boolean(), server_default=sa.true(), nullable=False),
        sa.Column("can_assign", sa.Boolean(), server_default=sa.true(), nullable=False),
        sa.Column("added_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.ForeignKeyConstraint(
            ["group_id"], ["groups.id"],
            name="fk_group_members_group_id_groups", ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["user_id"], ["users.id"],
            name="fk_group_members_user_id_users", ondelete="CASCADE",
        ),
        sa.UniqueConstraint("group_id", "user_id", name="uq_group_members_group_id_user_id"),
    )
    op.create_index("ix_group_members_user_id", "group_members", ["user_id"], unique=False)

    _lock_down_data_api(_PRIVATE_TABLES)


def downgrade() -> None:
    op.drop_index("ix_group_members_user_id", table_name="group_members")
    op.drop_table("group_members")
    op.drop_index("ix_groups_owner_id", table_name="groups")
    op.drop_table("groups")
