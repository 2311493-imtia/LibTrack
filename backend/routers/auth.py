"""Authentication routes: public signup and login."""

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from core.audit import log_event
from core.email import normalize_email_for_lookup
from core.security import create_access_token, dummy_verify, hash_password, verify_password
from database import get_db
from models.user import User
from schemas.auth import LoginRequest, SignupRequest, TokenResponse, UserRead

router = APIRouter(prefix="/api/auth", tags=["auth"])

INVALID_CREDENTIALS = "Invalid email or password"


@router.post("/signup", response_model=UserRead, status_code=status.HTTP_201_CREATED)
def signup(body: SignupRequest, request: Request, db: Session = Depends(get_db)):
    """Create a normal user account. Public signup can never create an admin."""
    if db.query(User).filter(User.email == body.email).first():
        raise HTTPException(status.HTTP_409_CONFLICT, "An account with this email already exists")

    user = User(
        email=body.email,
        name=body.name,
        password_hash=hash_password(body.password),
        role="user",  # set by the server, never from client input
    )
    db.add(user)
    try:
        db.flush()
    except IntegrityError:  # concurrent signup with the same email
        db.rollback()
        raise HTTPException(status.HTTP_409_CONFLICT, "An account with this email already exists")

    log_event(
        db, "signup", request=request, actor_id=user.id,
        target_type="user", target_id=user.id, details={"email": user.email},
    )
    db.commit()
    db.refresh(user)
    return user


@router.post("/login", response_model=TokenResponse)
def login(body: LoginRequest, request: Request, db: Session = Depends(get_db)):
    """Exchange email + password for a short-lived JWT access token."""
    email = normalize_email_for_lookup(body.email)  # same canonical form as signup
    user = db.query(User).filter(User.email == email).first()

    if user is None:
        dummy_verify(body.password)  # equalise timing with the wrong-password path
        log_event(db, "login_failure", request=request, actor_id=None,
                  details={"email": email, "reason": "unknown_email"})
        db.commit()
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, INVALID_CREDENTIALS,
                            headers={"WWW-Authenticate": "Bearer"})

    if not verify_password(body.password, user.password_hash):
        log_event(db, "login_failure", request=request, actor_id=None,
                  target_type="user", target_id=user.id,
                  details={"email": email, "reason": "wrong_password"})
        db.commit()
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, INVALID_CREDENTIALS,
                            headers={"WWW-Authenticate": "Bearer"})

    # Ban status is only revealed after a correct password.
    if user.is_banned:
        log_event(db, "login_failure", request=request, actor_id=None,
                  target_type="user", target_id=user.id,
                  details={"email": email, "reason": "banned"})
        db.commit()
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Account is banned")

    token, expires_in = create_access_token(user)
    log_event(db, "login_success", request=request, actor_id=user.id,
              target_type="user", target_id=user.id, details={"email": email})
    db.commit()
    return TokenResponse(access_token=token, expires_in=expires_in)
