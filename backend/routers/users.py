"""Routes for the signed-in user's own account: profile and password."""

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from core.audit import log_event
from core.deps import CurrentAuth, get_current_auth, get_current_user
from core.security import hash_password, verify_password
from core.sessions import revoke_user_sessions
from database import get_db
from models.user import User
from schemas.auth import PasswordChange, ProfileUpdate, UserRead

router = APIRouter(prefix="/api/users", tags=["users"])

EMAIL_TAKEN = "An account with this email already exists"


@router.get("/me", response_model=UserRead)
def read_me(user: User = Depends(get_current_user)):
    """Return the signed-in user's own profile."""
    return user


@router.patch("/me", response_model=UserRead)
def update_me(body: ProfileUpdate, request: Request, user: User = Depends(get_current_user),
              db: Session = Depends(get_db)):
    """Update your own name and/or email."""
    changes = {}
    if body.name is not None and body.name != user.name:
        changes["name"] = body.name
    if body.email is not None and body.email != user.email:
        if db.query(User).filter(User.email == body.email).first():
            raise HTTPException(status.HTTP_409_CONFLICT, EMAIL_TAKEN)
        changes["email"] = body.email
    if not changes:
        return user

    old_email = user.email
    for field, value in changes.items():
        setattr(user, field, value)
    log_event(db, "profile_updated", request=request, actor_id=user.id, target_type="user",
              target_id=user.id, details={"fields": sorted(changes), "old_email": old_email,
                                          "email": user.email})
    try:
        db.commit()
    except IntegrityError:          # concurrent change to the same email
        db.rollback()
        raise HTTPException(status.HTTP_409_CONFLICT, EMAIL_TAKEN)
    db.refresh(user)
    return user


@router.post("/me/password", status_code=status.HTTP_204_NO_CONTENT)
def change_password(body: PasswordChange, request: Request, auth: CurrentAuth = Depends(get_current_auth),
                    db: Session = Depends(get_db)):
    """Change your password. All your other sessions are signed out."""
    user = auth.user
    if not verify_password(body.current_password, user.password_hash):
        log_event(db, "password_change_failed", request=request, actor_id=user.id,
                  target_type="user", target_id=user.id, details={"reason": "wrong_current_password"})
        db.commit()
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Current password is incorrect")
    if verify_password(body.new_password, user.password_hash):
        raise HTTPException(422, "New password must be different from the current one")

    user.password_hash = hash_password(body.new_password)
    revoked = revoke_user_sessions(db, user.id, "password_change", except_session_id=auth.session.id,
                                   actor_id=user.id, request=request)
    log_event(db, "password_changed", request=request, actor_id=user.id, target_type="user",
              target_id=user.id, details={"other_sessions_revoked": revoked})
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
