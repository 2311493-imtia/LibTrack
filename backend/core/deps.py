"""FastAPI dependencies for authentication and role checks.

The user is re-loaded from the database on every request, so bans and role
changes take effect immediately (not when the 15-minute token expires). The
role claim inside the token is never used for authorization.

Every access token also carries the id of its login session ("sid"). The
session must still be active and belong to the token's user, so logout or
session revocation invalidates the access token immediately.
"""

from dataclasses import dataclass

import jwt
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from core.rbac import Permission, has_permission
from core.security import decode_access_token
from core.sessions import is_session_active
from database import get_db
from models.session import UserSession
from models.user import User

bearer_scheme = HTTPBearer(auto_error=False)


@dataclass
class CurrentAuth:
    user: User
    session: UserSession


def _unauthorized(detail: str) -> HTTPException:
    return HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail=detail,
        headers={"WWW-Authenticate": "Bearer"},
    )


def get_current_auth(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    db: Session = Depends(get_db),
) -> CurrentAuth:
    if credentials is None or credentials.scheme.lower() != "bearer":
        raise _unauthorized("Not authenticated")
    try:
        payload = decode_access_token(credentials.credentials)
        user_id = int(payload["sub"])
        session_id = int(payload["sid"])
    except (jwt.InvalidTokenError, KeyError, ValueError, TypeError):
        raise _unauthorized("Invalid or expired token") from None

    user = db.get(User, user_id)
    if user is None:
        raise _unauthorized("Invalid or expired token")
    if user.is_banned:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Account is banned")

    session = db.get(UserSession, session_id)
    if session is None or session.user_id != user.id or not is_session_active(session):
        raise _unauthorized("Session has ended")
    return CurrentAuth(user=user, session=session)


def get_current_user(auth: CurrentAuth = Depends(get_current_auth)) -> User:
    return auth.user


def require_admin(user: User = Depends(get_current_user)) -> User:
    """Admin-only routes (see core/rbac.py for the role/permission table)."""
    if not has_permission(user, Permission.ACCESS_ADMIN):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN, detail="Admin privileges required"
        )
    return user
