"""SQLAlchemy model for the `books` table.

Ownership (added in migration 0005, all nullable so existing books are unchanged):
  owner_id        set  -> personal book of that user
  group_id        set  -> group book, shared with the group's members
  both NULL            -> library catalogue book (every book created before
                          this feature; read-only for non-admins)
  assigned_to_id       -> group member a group book is assigned to
A book is never personal and in a group at the same time.

Moderation: an admin can hide a book (is_hidden + hidden_reason). Hidden
books are visible only to admins and to the owner of a personal book.
"""

from datetime import datetime

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Column,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    false,
)

from database import Base


class Book(Base):
    __tablename__ = "books"
    __table_args__ = (
        UniqueConstraint("isbn", name="uq_books_isbn"),
        CheckConstraint("owner_id IS NULL OR group_id IS NULL", name="ck_books_single_owner"),
        Index("ix_books_owner_id", "owner_id"),
        Index("ix_books_group_id", "group_id"),
        Index("ix_books_assigned_to_id", "assigned_to_id"),
    )

    id = Column(Integer, primary_key=True, index=True)
    title = Column(String(200), nullable=False)
    author = Column(String(100), nullable=False)
    isbn = Column(String(13), nullable=False)
    category = Column(String(50), nullable=False)
    publisher = Column(String(100), nullable=True)
    published_year = Column(Integer, nullable=True)
    total_copies = Column(Integer, nullable=False)
    available_copies = Column(Integer, nullable=False)
    description = Column(Text, nullable=True)
    created_at = Column(
        DateTime, nullable=False, default=lambda: datetime.now()
    )
    owner_id = Column(
        Integer,
        ForeignKey("users.id", ondelete="SET NULL", name="fk_books_owner_id_users"),
        nullable=True,
    )
    group_id = Column(
        Integer,
        ForeignKey("groups.id", ondelete="SET NULL", name="fk_books_group_id_groups"),
        nullable=True,
    )
    assigned_to_id = Column(
        Integer,
        ForeignKey("users.id", ondelete="SET NULL", name="fk_books_assigned_to_id_users"),
        nullable=True,
    )
    is_hidden = Column(Boolean, nullable=False, default=False, server_default=false())
    hidden_reason = Column(String(500), nullable=True)
