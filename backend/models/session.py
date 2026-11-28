"""SQLAlchemy models for login sessions and their refresh tokens.

user_sessions   one row per login (a "session" the user can see and revoke)
refresh_tokens  one row per refresh token ever issued for a session. Rotated
                tokens are kept (rotated_at set) so that presenting an old
                token again can be detected as reuse and revoke the session.

Only the SHA-256 hash of a refresh token is ever stored; the raw token exists
only in the user's HttpOnly cookie.
"""

from sqlalchemy import (
    CheckConstraint,
    Column,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    UniqueConstraint,
    func,
)

from database import Base
from models.user import utcnow

# Why a session ended. Enforced by a CHECK constraint in the database too.
REVOKE_REASONS = (
    "logout",           # user logged out
    "user_revoked",     # user revoked it from the session list
    "reuse_detected",   # a rotated refresh token was presented again
    "session_limit",    # oldest session revoked when the 10-session limit was exceeded
    "banned",           # account banned
    "password_change",  # other sessions revoked after a password change
    "admin",            # revoked by an admin
)

_REASONS_SQL = ", ".join(f"'{r}'" for r in REVOKE_REASONS)


class UserSession(Base):
    __tablename__ = "user_sessions"
    __table_args__ = (
        CheckConstraint(
            f"revoked_reason IS NULL OR revoked_reason IN ({_REASONS_SQL})",
            name="ck_user_sessions_revoked_reason",
        ),
        CheckConstraint(
            "(revoked_at IS NULL) = (revoked_reason IS NULL)",
            name="ck_user_sessions_revocation_consistent",
        ),
        CheckConstraint("expires_at > created_at", name="ck_user_sessions_expiry_after_creation"),
        Index("ix_user_sessions_user_id_revoked_at", "user_id", "revoked_at"),
    )

    id = Column(Integer, primary_key=True)
    user_id = Column(
        Integer,
        ForeignKey("users.id", ondelete="CASCADE", name="fk_user_sessions_user_id_users"),
        nullable=False,
    )
    created_at = Column(
        DateTime(timezone=True), nullable=False, default=utcnow, server_default=func.now()
    )
    last_used_at = Column(
        DateTime(timezone=True), nullable=False, default=utcnow, server_default=func.now()
    )
    # Absolute cap (login time + 30 days); refreshing never extends it.
    expires_at = Column(DateTime(timezone=True), nullable=False)
    revoked_at = Column(DateTime(timezone=True), nullable=True)
    revoked_reason = Column(String(30), nullable=True)
    created_ip = Column(String(45), nullable=True)
    last_ip = Column(String(45), nullable=True)
    user_agent = Column(String(512), nullable=True)

    def __repr__(self) -> str:
        return f"<UserSession id={self.id} user_id={self.user_id} revoked={self.revoked_reason!r}>"


class RefreshToken(Base):
    __tablename__ = "refresh_tokens"
    __table_args__ = (
        UniqueConstraint("token_hash", name="uq_refresh_tokens_token_hash"),
        CheckConstraint("length(token_hash) = 64", name="ck_refresh_tokens_token_hash_length"),
        CheckConstraint("expires_at > created_at", name="ck_refresh_tokens_expiry_after_creation"),
        # A token can never be its own replacement.
        CheckConstraint(
            "replaced_by_id IS NULL OR replaced_by_id <> id",
            name="ck_refresh_tokens_not_self_replaced",
        ),
        # Only a rotated (used) token can have a replacement.
        CheckConstraint(
            "replaced_by_id IS NULL OR rotated_at IS NOT NULL",
            name="ck_refresh_tokens_replaced_requires_rotated",
        ),
        Index("ix_refresh_tokens_session_id", "session_id"),
        # Lets Postgres find referencing rows quickly for ON DELETE SET NULL.
        Index("ix_refresh_tokens_replaced_by_id", "replaced_by_id"),
    )

    id = Column(Integer, primary_key=True)
    session_id = Column(
        Integer,
        ForeignKey(
            "user_sessions.id", ondelete="CASCADE", name="fk_refresh_tokens_session_id_user_sessions"
        ),
        nullable=False,
    )
    token_hash = Column(String(64), nullable=False)  # SHA-256 hex; never the raw token
    created_at = Column(
        DateTime(timezone=True), nullable=False, default=utcnow, server_default=func.now()
    )
    # Idle expiry: issue time + 7 days, never later than the session's expires_at.
    expires_at = Column(DateTime(timezone=True), nullable=False)
    # Set exactly once, by an atomic UPDATE ... WHERE rotated_at IS NULL.
    rotated_at = Column(DateTime(timezone=True), nullable=True)
    replaced_by_id = Column(
        Integer,
        ForeignKey(
            "refresh_tokens.id", ondelete="SET NULL", name="fk_refresh_tokens_replaced_by_id_refresh_tokens"
        ),
        nullable=True,
    )

    def __repr__(self) -> str:  # never include token_hash
        return f"<RefreshToken id={self.id} session_id={self.session_id} rotated={self.rotated_at is not None}>"
