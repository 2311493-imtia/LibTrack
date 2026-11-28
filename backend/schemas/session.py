"""Pydantic schemas for the session list. Never includes token hashes."""

from datetime import datetime

from pydantic import BaseModel, ConfigDict


class SessionRead(BaseModel):
    """Safe view of one of the signed-in user's own sessions."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    created_at: datetime
    last_used_at: datetime
    expires_at: datetime
    created_ip: str | None = None
    last_ip: str | None = None
    user_agent: str | None = None
    current: bool = False


class RevokedCount(BaseModel):
    revoked: int
