"""SQLAlchemy model for the `users` table."""

from datetime import datetime, timezone

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Column,
    DateTime,
    Index,
    Integer,
    String,
    UniqueConstraint,
    false,
    func,
)

from database import Base

ROLES = ("user", "admin")


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class User(Base):
    __tablename__ = "users"
    __table_args__ = (
        UniqueConstraint("email", name="uq_users_email"),
        CheckConstraint("role IN ('user', 'admin')", name="ck_users_role"),
        Index("ix_users_created_at", "created_at"),
    )

    id = Column(Integer, primary_key=True)
    email = Column(String(254), nullable=False)  # stored trimmed + lowercase
    name = Column(String(100), nullable=False)
    password_hash = Column(String(255), nullable=False)  # never returned by the API
    role = Column(String(10), nullable=False, default="user", server_default="user")
    is_banned = Column(Boolean, nullable=False, default=False, server_default=false())
    ban_reason = Column(String(500), nullable=True)
    banned_at = Column(DateTime(timezone=True), nullable=True)
    failed_login_count = Column(Integer, nullable=False, default=0, server_default="0")
    locked_until = Column(DateTime(timezone=True), nullable=True)
    created_at = Column(
        DateTime(timezone=True), nullable=False, default=utcnow, server_default=func.now()
    )
    updated_at = Column(
        DateTime(timezone=True),
        nullable=False,
        default=utcnow,
        server_default=func.now(),
        onupdate=utcnow,
    )

    def __repr__(self) -> str:  # never include password_hash
        return f"<User id={self.id} email={self.email!r} role={self.role!r}>"
