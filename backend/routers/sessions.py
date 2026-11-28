"""The signed-in user's own sessions: list them, revoke one, revoke all others.

Users can only see and revoke their own sessions; another user's session id
answers 404 so session ids cannot be probed.
"""

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from sqlalchemy.orm import Session

from core.auth_cookies import clear_refresh_cookie
from core.deps import CurrentAuth, get_current_auth
from core.sessions import is_session_active, list_active_sessions, revoke_session, revoke_user_sessions
from database import get_db
from models.session import UserSession
from schemas.session import RevokedCount, SessionRead

router = APIRouter(prefix="/api/sessions", tags=["sessions"])


@router.get("/me", response_model=list[SessionRead])
def list_my_sessions(auth: CurrentAuth = Depends(get_current_auth), db: Session = Depends(get_db)):
    """The current user's active sessions, most recently used first."""
    result = []
    for s in list_active_sessions(db, auth.user.id):
        item = SessionRead.model_validate(s)
        item.current = s.id == auth.session.id
        result.append(item)
    return result


@router.delete("/others", response_model=RevokedCount)
def revoke_other_sessions(request: Request, auth: CurrentAuth = Depends(get_current_auth),
                          db: Session = Depends(get_db)):
    """Revoke every active session of the current user except this one."""
    count = revoke_user_sessions(db, auth.user.id, "user_revoked", except_session_id=auth.session.id,
                                 actor_id=auth.user.id, request=request)
    db.commit()
    return RevokedCount(revoked=count)


@router.delete("/{session_id}", status_code=status.HTTP_204_NO_CONTENT)
def revoke_my_session(session_id: int, request: Request, auth: CurrentAuth = Depends(get_current_auth),
                      db: Session = Depends(get_db)):
    """Revoke one of the current user's own active sessions."""
    target = db.get(UserSession, session_id)
    if target is None or target.user_id != auth.user.id or not is_session_active(target):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Session not found")
    revoke_session(db, target, "user_revoked", actor_id=auth.user.id, request=request)
    db.commit()
    resp = Response(status_code=status.HTTP_204_NO_CONTENT)
    if target.id == auth.session.id:            # revoking the current session = log out here
        clear_refresh_cookie(resp)
    return resp
