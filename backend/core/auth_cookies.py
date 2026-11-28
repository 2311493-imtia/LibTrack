"""Refresh-token cookie and Origin check.

The refresh token lives only in this cookie:
  HttpOnly         JavaScript can never read it (XSS cannot steal it)
  Secure           sent over HTTPS only (COOKIE_SECURE=true by default)
  SameSite=Strict  never sent on cross-site requests (CSRF)
  Path=/api/auth   only sent to the refresh and logout endpoints
  no Domain        host-only cookie
"""

from datetime import datetime
from urllib.parse import urlsplit

from fastapi import HTTPException, Request, Response, status

from core.config import get_settings
from core.sessions import as_utc
from models.user import utcnow

REFRESH_COOKIE_NAME = "libtrack_refresh"
REFRESH_COOKIE_PATH = "/api/auth"


def set_refresh_cookie(response: Response, raw_token: str, expires_at: datetime) -> None:
    max_age = max(0, int((as_utc(expires_at) - utcnow()).total_seconds()))
    response.set_cookie(
        key=REFRESH_COOKIE_NAME,
        value=raw_token,
        max_age=max_age,
        path=REFRESH_COOKIE_PATH,
        secure=get_settings().cookie_secure,
        httponly=True,
        samesite="strict",
    )


def clear_refresh_cookie(response: Response) -> None:
    response.delete_cookie(
        key=REFRESH_COOKIE_NAME,
        path=REFRESH_COOKIE_PATH,
        secure=get_settings().cookie_secure,
        httponly=True,
        samesite="strict",
    )


def no_store(response: Response) -> None:
    """Token responses must never be cached."""
    response.headers["Cache-Control"] = "no-store"
    response.headers["Pragma"] = "no-cache"


def require_same_origin(request: Request) -> None:
    """Reject cross-site requests to the cookie-authenticated endpoints.

    Browsers send an Origin header on POST requests. When present it must match
    the Host the request was sent to; "null" and malformed origins are refused.
    Requests without Origin (non-browser clients) rely on SameSite=Strict.
    """
    origin = request.headers.get("origin")
    if origin is None:
        return
    host = (request.headers.get("host") or "").lower()
    parsed = urlsplit(origin.strip())
    if parsed.scheme not in ("http", "https") or not parsed.netloc or parsed.netloc.lower() != host:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Cross-origin request refused")
