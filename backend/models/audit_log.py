"""SQLAlchemy model for the `audit_logs` table."""

from sqlalchemy import JSON, Column, DateTime, ForeignKey, Integer, String, func

from database import Base
from models.user import utcnow


class AuditLog(Base):
    __tablename__ = "audit_logs"

    id = Column(Integer, primary_key=True)
    created_at = Column(
        DateTime(timezone=True),
        nullable=False,
        default=utcnow,
        server_default=func.now(),
        index=True,
    )
    # Nullable: failed logins for unknown emails and CLI actions have no actor.
    actor_id = Column(
        Integer,
        ForeignKey("users.id", ondelete="SET NULL", name="fk_audit_logs_actor_id_users"),
        nullable=True,
        index=True,
    )
    action = Column(String(50), nullable=False, index=True)
    target_type = Column(String(50), nullable=True)
    target_id = Column(String(64), nullable=True)
    ip = Column(String(45), nullable=True)
    user_agent = Column(String(512), nullable=True)
    details = Column(JSON, nullable=True)  # never contains passwords, hashes or tokens
