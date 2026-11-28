"""Book ownership, group sharing and moderation columns on books.

Adds owner_id, group_id, assigned_to_id (nullable) and is_hidden (default
false) + hidden_reason (nullable).

Additive and data-preserving:
  * only NEW columns; no existing column is changed, renamed or dropped;
  * no UPDATE/DELETE: every existing book keeps all its data and gets NULL in
    the new columns, which makes it a library "catalogue" book (readable by
    all signed-in users, changeable only by admins);
  * foreign keys use ON DELETE SET NULL, so deleting a user or group never
    deletes a book.

On SQLite (tests only) batch mode rebuilds the table to add the constraints;
on PostgreSQL these are plain ALTER TABLE ... ADD statements.

Revision ID: 0005
Revises: 0004
Create Date: 2026-11-25
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

# revision identifiers, used by Alembic.
revision: str = "0005"
down_revision: Union[str, Sequence[str], None] = "0004"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    with op.batch_alter_table("books") as batch:
        batch.add_column(sa.Column("owner_id", sa.Integer(), nullable=True))
        batch.add_column(sa.Column("group_id", sa.Integer(), nullable=True))
        batch.add_column(sa.Column("assigned_to_id", sa.Integer(), nullable=True))
        # Moderation. Existing books get is_hidden = false (still visible as before).
        batch.add_column(sa.Column("is_hidden", sa.Boolean(), server_default=sa.false(), nullable=False))
        batch.add_column(sa.Column("hidden_reason", sa.String(length=500), nullable=True))
        batch.create_foreign_key(
            "fk_books_owner_id_users", "users", ["owner_id"], ["id"], ondelete="SET NULL"
        )
        batch.create_foreign_key(
            "fk_books_group_id_groups", "groups", ["group_id"], ["id"], ondelete="SET NULL"
        )
        batch.create_foreign_key(
            "fk_books_assigned_to_id_users", "users", ["assigned_to_id"], ["id"], ondelete="SET NULL"
        )
        batch.create_check_constraint("ck_books_single_owner", "owner_id IS NULL OR group_id IS NULL")
        batch.create_index("ix_books_owner_id", ["owner_id"], unique=False)
        batch.create_index("ix_books_group_id", ["group_id"], unique=False)
        batch.create_index("ix_books_assigned_to_id", ["assigned_to_id"], unique=False)


def downgrade() -> None:
    # Removes only the sharing columns added above; the book records themselves stay.
    with op.batch_alter_table("books") as batch:
        batch.drop_index("ix_books_assigned_to_id")
        batch.drop_index("ix_books_group_id")
        batch.drop_index("ix_books_owner_id")
        batch.drop_constraint("ck_books_single_owner", type_="check")
        batch.drop_constraint("fk_books_assigned_to_id_users", type_="foreignkey")
        batch.drop_constraint("fk_books_group_id_groups", type_="foreignkey")
        batch.drop_constraint("fk_books_owner_id_users", type_="foreignkey")
        batch.drop_column("hidden_reason")
        batch.drop_column("is_hidden")
        batch.drop_column("assigned_to_id")
        batch.drop_column("group_id")
        batch.drop_column("owner_id")
