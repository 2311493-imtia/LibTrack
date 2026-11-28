"""Pydantic schemas for shared groups and their members."""

from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field, field_validator

GROUP_NAME_MAX = 100


def _clean_required(value: str, label: str) -> str:
    value = value.strip()
    if not value:
        raise ValueError(f"{label} must not be blank")
    return value


# ---------------------------------------------------------------------------
# Requests
# ---------------------------------------------------------------------------
class GroupCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: str = Field(min_length=1, max_length=GROUP_NAME_MAX)

    @field_validator("name")
    @classmethod
    def _name(cls, v: str) -> str:
        return _clean_required(v, "Name")


class GroupRename(GroupCreate):
    pass


class MemberAdd(BaseModel):
    model_config = ConfigDict(extra="forbid")
    email: str = Field(min_length=3, max_length=254)
    can_create: bool = True
    can_update: bool = True
    can_assign: bool = True


class MemberUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    can_create: bool | None = None
    can_update: bool | None = None
    can_assign: bool | None = None


# ---------------------------------------------------------------------------
# Responses
# ---------------------------------------------------------------------------
class UserBrief(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    name: str
    email: str


class GroupSummary(BaseModel):
    id: int
    name: str
    created_at: datetime
    owner: UserBrief
    is_owner: bool
    member_count: int          # including the owner


class MemberRead(BaseModel):
    user: UserBrief
    can_create: bool
    can_update: bool
    can_assign: bool
    added_at: datetime


class MyPermissions(BaseModel):
    is_owner: bool
    can_create: bool
    can_update: bool
    can_assign: bool


class GroupDetail(BaseModel):
    id: int
    name: str
    created_at: datetime
    owner: UserBrief
    members: list[MemberRead]
    my_permissions: MyPermissions
