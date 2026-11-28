"""Authentication routes: signup, login, refresh and logout."""

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from fastapi.responses import JSONResponse
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from core.audit import log_event
from core.auth_cookies import (
    REFRESH_COOKIE_NAME,
    clear_refresh_cookie,
    no_store,
    require_same_origin,
    set_refresh_cookie,
)
from core.client_ip import client_ip, user_agent
from core.email import normalize_email_for_lookup
from core.rate_limit import RETRY_AFTER_SECONDS, login_blocked
from core.security import create_access_token, dummy_verify, hash_password, verify_password
from core.sessions import (
    SessionError,
    SessionUserBanned,
    create_session,
    find_session_by_refresh_token,
    refresh_token_expires_at,
    revoke_session,
    rotate_refresh_token,
)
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
def login(body: LoginRequest, request: Request, response: Response, db: Session = Depends(get_db)):
    """Exchange email + password for a short-lived access token and a refresh cookie."""
    email = normalize_email_for_lookup(body.email)  # same canonical form as signup

    # Brute-force protection (per email and per IP), checked before anything else.
    blocked = login_blocked(db, email, client_ip(request))
    if blocked:
        log_event(db, "login_rate_limited", request=request, actor_id=None,
                  details={"email": email, "limit": blocked})
        db.commit()
        raise HTTPException(status.HTTP_429_TOO_MANY_REQUESTS,
                            "Too many failed login attempts. Please try again later.",
                            headers={"Retry-After": str(RETRY_AFTER_SECONDS)})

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

    session, refresh_token = create_session(
        db, user, ip=client_ip(request), user_agent=user_agent(request), request=request
    )
    token, expires_in = create_access_token(user, session.id)
    log_event(db, "login_success", request=request, actor_id=user.id,
              target_type="user", target_id=user.id, details={"email": email})
    expires_at = refresh_token_expires_at(db, refresh_token)
    db.commit()

    set_refresh_cookie(response, refresh_token, expires_at)
    no_store(response)
    return TokenResponse(access_token=token, expires_in=expires_in)


def _session_error_response(exc: SessionError) -> JSONResponse:
    """401 (403 for banned) that also clears the now-useless refresh cookie."""
    if isinstance(exc, SessionUserBanned):
        resp = JSONResponse({"detail": "Account is banned"}, status_code=status.HTTP_403_FORBIDDEN)
    else:
        resp = JSONResponse({"detail": "Session expired or invalid"},
                            status_code=status.HTTP_401_UNAUTHORIZED,
                            headers={"WWW-Authenticate": "Bearer"})
    clear_refresh_cookie(resp)
    no_store(resp)
    return resp


@router.post("/refresh", response_model=TokenResponse)
def refresh(request: Request, response: Response, db: Session = Depends(get_db)):
    """Rotate the refresh cookie and issue a new access token.

    A reused (already rotated) refresh token revokes the whole session.
    """
    require_same_origin(request)
    raw = request.cookies.get(REFRESH_COOKIE_NAME)
    try:
        session, new_refresh, user = rotate_refresh_token(
            db, raw, ip=client_ip(request), user_agent=user_agent(request), request=request
        )
    except SessionError as exc:
        db.rollback()
        return _session_error_response(exc)

    token, expires_in = create_access_token(user, session.id)
    expires_at = refresh_token_expires_at(db, new_refresh)
    db.commit()

    set_refresh_cookie(response, new_refresh, expires_at)
    no_store(response)
    return TokenResponse(access_token=token, expires_in=expires_in)


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
def logout(request: Request, db: Session = Depends(get_db)):
    """Revoke the session behind the refresh cookie and clear the cookie.

    Always answers 204, so it reveals nothing about the cookie's validity.
    """
    require_same_origin(request)
    session = find_session_by_refresh_token(db, request.cookies.get(REFRESH_COOKIE_NAME))
    if session is not None and revoke_session(db, session, "logout", actor_id=session.user_id,
                                              request=request):
        db.commit()
    resp = Response(status_code=status.HTTP_204_NO_CONTENT)
    clear_refresh_cookie(resp)
    no_store(resp)
    return resp
