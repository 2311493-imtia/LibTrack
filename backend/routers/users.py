"""Routes for the signed-in user's own account."""

from fastapi import APIRouter, Depends

from core.deps import get_current_user
from models.user import User
from schemas.auth import UserRead

router = APIRouter(prefix="/api/users", tags=["users"])


@router.get("/me", response_model=UserRead)
def read_me(user: User = Depends(get_current_user)):
    """Return the signed-in user's own profile."""
    return user
