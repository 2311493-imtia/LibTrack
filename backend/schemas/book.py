"""Pydantic schemas for Book requests and responses."""

from datetime import datetime

from pydantic import BaseModel, Field, field_validator, ConfigDict


class BookCreate(BaseModel):
    title: str = Field(..., min_length=1, description="Book title")
    author: str = Field(..., min_length=1, description="Book author")
    isbn: str = Field(..., min_length=1, description="ISBN (13 characters)")
    category: str = Field(..., min_length=1, description="Book category")
    publisher: str | None = Field(default=None, max_length=100, description="Publisher")
    published_year: int | None = Field(default=None, ge=1000, le=2100, description="Published year")
    total_copies: int = Field(..., gt=0, description="Total number of copies")
    available_copies: int | None = Field(
        default=None, ge=0,
        description="Available copies (defaults to total_copies)"
    )
    description: str | None = Field(default=None, max_length=500, description="Book description")
    # Sharing: omit group_id for a personal book; set it to add the book to a group.
    group_id: int | None = Field(default=None, gt=0, description="Group to share the book with")
    assigned_to_id: int | None = Field(default=None, gt=0, description="Group member to assign it to")

    model_config = ConfigDict(extra="forbid")

    @field_validator("published_year")
    @classmethod
    def validate_published_year(cls, v):
        if v is not None and (v < 1000 or v > 2100):
            raise ValueError("Published year must be between 1000 and 2100")
        return v


class BookUpdate(BaseModel):
    title: str | None = Field(default=None, min_length=1, description="Book title")
    author: str | None = Field(default=None, min_length=1, description="Book author")
    isbn: str | None = Field(default=None, min_length=1, description="ISBN (13 characters)")
    category: str | None = Field(default=None, min_length=1, description="Book category")
    publisher: str | None = Field(default=None, max_length=100, description="Publisher")
    published_year: int | None = Field(default=None, ge=1000, le=2100, description="Published year")
    total_copies: int | None = Field(default=None, gt=0, description="Total number of copies")
    available_copies: int | None = Field(
        default=None, ge=0,
        description="Available copies"
    )
    description: str | None = Field(default=None, max_length=500, description="Book description")
    # Sending this field (even null) is an assignment and needs the assign permission.
    assigned_to_id: int | None = Field(default=None, gt=0, description="Group member to assign it to")


class BookResponse(BaseModel):
    id: int
    title: str
    author: str
    isbn: str
    category: str
    publisher: str | None = None
    published_year: int | None = None
    total_copies: int
    available_copies: int
    description: str | None = None
    created_at: datetime | None = None
    owner_id: int | None = None
    group_id: int | None = None
    assigned_to_id: int | None = None
    is_hidden: bool = False
    hidden_reason: str | None = None
    # What the signed-in user may do with this book (computed by the server).
    can_edit: bool = False
    can_delete: bool = False
    can_assign: bool = False

    model_config = ConfigDict(from_attributes=True)
