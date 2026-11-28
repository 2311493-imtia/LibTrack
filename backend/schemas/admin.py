"""Pydantic schemas for the admin dashboard API. Never include password or token hashes."""

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from schemas.book import BookResponse
from schemas.session import SessionRead

REASON_MAX = 500


def _reason(value: str) -> str:
    value = value.strip()
    if not value:
        raise ValueError("A reason is required")
    return value


# ---------------------------------------------------------------------------
# Requests
# ---------------------------------------------------------------------------
class ReasonRequest(BaseModel):
    """Ban, unban and hide all require a short reason (stored in the audit log)."""

    model_config = ConfigDict(extra="forbid")
    reason: str = Field(min_length=1, max_length=REASON_MAX)

    @field_validator("reason")
    @classmethod
    def _clean(cls, v: str) -> str:
        return _reason(v)


class RoleChange(BaseModel):
    model_config = ConfigDict(extra="forbid")
    role: Literal["user", "admin"]


class BulkBanRequest(ReasonRequest):
    action: Literal["ban", "unban"]
    user_ids: list[int] = Field(min_length=1, max_length=100)

    @field_validator("user_ids")
    @classmethod
    def _unique_positive(cls, v: list[int]) -> list[int]:
        if any(i <= 0 for i in v):
            raise ValueError("User ids must be positive")
        return list(dict.fromkeys(v))          # drop duplicates, keep order


# ---------------------------------------------------------------------------
# Responses
# ---------------------------------------------------------------------------
class AdminUser(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    email: str
    name: str
    role: str
    is_banned: bool
    ban_reason: str | None = None
    banned_at: datetime | None = None
    created_at: datetime | None = None


class UserPage(BaseModel):
    items: list[AdminUser]
    total: int
    limit: int
    offset: int


class AdminGroup(BaseModel):
    id: int
    name: str
    role: Literal["owner", "member"]
    created_at: datetime


class AuditEntry(BaseModel):
    id: int
    created_at: datetime
    action: str
    actor_id: int | None
    actor_email: str | None
    target_type: str | None
    target_id: str | None
    ip: str | None
    user_agent: str | None
    details: dict[str, Any] | None


class AuditPage(BaseModel):
    items: list[AuditEntry]
    total: int
    limit: int
    offset: int


class UserDetail(BaseModel):
    user: AdminUser
    books: list[BookResponse]
    groups: list[AdminGroup]
    sessions: list[SessionRead]
    activity: list[AuditEntry]


class BookPage(BaseModel):
    items: list[BookResponse]
    total: int
    limit: int
    offset: int


class BulkResult(BaseModel):
    user_id: int
    ok: bool
    detail: str


class BulkResponse(BaseModel):
    action: str
    succeeded: int
    failed: int
    results: list[BulkResult]


class RevokedCount(BaseModel):
    revoked: int


class AdminStats(BaseModel):
    total_users: int
    admins: int
    banned_users: int
    new_users_7d: int
    total_books: int
    hidden_books: int
    new_books_7d: int
    total_groups: int
    new_groups_7d: int
    active_sessions: int
    failed_logins_24h: int


class FailedLoginCount(BaseModel):
    key: str | None              # IP address or attempted email
    failures: int
    last_attempt: datetime
    blocked_now: bool            # currently refused by the login rate limit


class SecurityOverview(BaseModel):
    window_hours: int
    failed_logins: int
    rate_limited_attempts: int
    by_ip: list[FailedLoginCount]
    by_account: list[FailedLoginCount]
    recent_token_reuse: list[AuditEntry]
    banned_users: int


class IdsRequest(BaseModel):
    """One or many ids for bulk moderation."""

    model_config = ConfigDict(extra="forbid")
    ids: list[int] = Field(min_length=1, max_length=100)

    @field_validator("ids")
    @classmethod
    def _unique_positive(cls, v: list[int]) -> list[int]:
        if any(i <= 0 for i in v):
            raise ValueError("Ids must be positive")
        return list(dict.fromkeys(v))


class BulkDeleteResponse(BaseModel):
    deleted: list[int]
    not_found: list[int]


class AdminGroupRow(BaseModel):
    id: int
    name: str
    owner_id: int
    owner_email: str
    member_count: int          # including the owner
    book_count: int
    created_at: datetime


class GroupPage(BaseModel):
    items: list[AdminGroupRow]
    total: int
    limit: int
    offset: int
