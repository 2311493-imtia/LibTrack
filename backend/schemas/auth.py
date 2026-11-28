"""Pydantic schemas for signup, login and user responses."""

from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field, field_validator

from core.email import InvalidEmailError, normalize_email
from core.security import PASSWORD_MAX_LENGTH, password_problem


class SignupRequest(BaseModel):
    """Public signup. Only these three fields are accepted (extra="forbid"),
    so a client can never send role, is_admin or anything else."""

    model_config = ConfigDict(extra="forbid")

    email: str = Field(json_schema_extra={"format": "email"})
    name: str = Field(min_length=1, max_length=100)
    password: str = Field(max_length=PASSWORD_MAX_LENGTH)

    @field_validator("email")
    @classmethod
    def _normalize_email(cls, v: str) -> str:
        try:
            return normalize_email(v)  # shared with login and create_admin
        except InvalidEmailError:
            raise ValueError("Invalid email address") from None

    @field_validator("name")
    @classmethod
    def _clean_name(cls, v: str) -> str:
        v = v.strip()
        if not v:
            raise ValueError("Name must not be blank")
        return v

    @field_validator("password")
    @classmethod
    def _strong_password(cls, v: str) -> str:
        problem = password_problem(v)
        if problem:
            raise ValueError(problem)
        return v


class LoginRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    email: str = Field(min_length=1, max_length=254)
    # Generous limit: the password is HMAC'd first, so length can't slow Argon2.
    password: str = Field(min_length=1, max_length=1024)


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    expires_in: int  # seconds


class UserRead(BaseModel):
    """Safe public view of a user: never includes password_hash or lockout data."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    email: str
    name: str
    role: str
    is_banned: bool
    created_at: datetime | None = None


class ProfileUpdate(BaseModel):
    """Change your own name and/or email. Role and ban status can never be set here."""

    model_config = ConfigDict(extra="forbid")

    name: str | None = Field(default=None, min_length=1, max_length=100)
    email: str | None = Field(default=None, json_schema_extra={"format": "email"})

    @field_validator("name")
    @classmethod
    def _clean_name(cls, v: str | None) -> str | None:
        if v is None:
            return None
        v = v.strip()
        if not v:
            raise ValueError("Name must not be blank")
        return v

    @field_validator("email")
    @classmethod
    def _normalize_email(cls, v: str | None) -> str | None:
        if v is None:
            return None
        try:
            return normalize_email(v)
        except InvalidEmailError:
            raise ValueError("Invalid email address") from None


class PasswordChange(BaseModel):
    model_config = ConfigDict(extra="forbid")

    current_password: str = Field(min_length=1, max_length=1024)
    new_password: str = Field(max_length=PASSWORD_MAX_LENGTH)

    @field_validator("new_password")
    @classmethod
    def _strong_password(cls, v: str) -> str:
        problem = password_problem(v)
        if problem:
            raise ValueError(problem)
        return v
