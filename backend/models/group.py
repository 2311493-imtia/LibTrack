"""SQLAlchemy models for shared groups.

groups         a team with one owner (the creator)
group_members  the other users in the group, each with permission flags
               (can_create / can_update / can_assign) for the group's books

The shared resource is the book itself: books.group_id puts a book in a group.

The owner is stored in groups.owner_id (not as a group_members row) and
always has every permission.
"""

from sqlalchemy import (
    Boolean,
    Column,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    UniqueConstraint,
    func,
    true,
)

from database import Base
from models.user import utcnow


class Group(Base):
    __tablename__ = "groups"
    __table_args__ = (Index("ix_groups_owner_id", "owner_id"),)

    id = Column(Integer, primary_key=True)
    name = Column(String(100), nullable=False)
    owner_id = Column(
        Integer,
        ForeignKey("users.id", ondelete="CASCADE", name="fk_groups_owner_id_users"),
        nullable=False,
    )
    created_at = Column(
        DateTime(timezone=True), nullable=False, default=utcnow, server_default=func.now()
    )
    updated_at = Column(
        DateTime(timezone=True), nullable=False, default=utcnow,
        server_default=func.now(), onupdate=utcnow,
    )


class GroupMember(Base):
    __tablename__ = "group_members"
    __table_args__ = (
        UniqueConstraint("group_id", "user_id", name="uq_group_members_group_id_user_id"),
        Index("ix_group_members_user_id", "user_id"),
    )

    id = Column(Integer, primary_key=True)
    group_id = Column(
        Integer,
        ForeignKey("groups.id", ondelete="CASCADE", name="fk_group_members_group_id_groups"),
        nullable=False,
    )
    user_id = Column(
        Integer,
        ForeignKey("users.id", ondelete="CASCADE", name="fk_group_members_user_id_users"),
        nullable=False,
    )
    # What this member may do with the group's books (the owner can change these).
    can_create = Column(Boolean, nullable=False, default=True, server_default=true())
    can_update = Column(Boolean, nullable=False, default=True, server_default=true())
    can_assign = Column(Boolean, nullable=False, default=True, server_default=true())
    added_at = Column(
        DateTime(timezone=True), nullable=False, default=utcnow, server_default=func.now()
    )
