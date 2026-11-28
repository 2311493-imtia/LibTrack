"""Brute-force protection for login, based on the audit log.

Failed logins are already written to audit_logs (action "login_failure", with
the attempted email in details and the client IP). We count them:

  * per email: MAX_FAILURES_PER_EMAIL failures within WINDOW since that
    email's last successful login -> further attempts are refused (429);
  * per IP:    MAX_FAILURES_PER_IP failures within WINDOW -> refused (429).

The email limit applies whether or not the account exists, so the 429 does not
reveal which emails are registered. Stored in the database, so it works on
serverless deployments (Vercel) where in-memory counters would reset.
"""

from datetime import timedelta

from sqlalchemy import func, select

from core.sessions import as_utc
from models.audit_log import AuditLog
from models.user import utcnow

WINDOW = timedelta(minutes=15)
MAX_FAILURES_PER_EMAIL = 5
MAX_FAILURES_PER_IP = 20
RETRY_AFTER_SECONDS = int(WINDOW.total_seconds())


def _audit_email():
    return AuditLog.details["email"].as_string()


def failures_for_email(db, email: str, now=None) -> int:
    now = now or utcnow()
    since = now - WINDOW
    last_success = as_utc(db.execute(            # as_utc: SQLite returns naive UTC datetimes
        select(func.max(AuditLog.created_at)).where(
            AuditLog.action == "login_success", _audit_email() == email, AuditLog.created_at >= since,
        )
    ).scalar())
    start = max(since, last_success) if last_success is not None else since
    return db.execute(
        select(func.count(AuditLog.id)).where(
            AuditLog.action == "login_failure", _audit_email() == email, AuditLog.created_at > start,
        )
    ).scalar() or 0


def failures_for_ip(db, ip: str | None, now=None) -> int:
    if not ip:
        return 0
    since = (now or utcnow()) - WINDOW
    return db.execute(
        select(func.count(AuditLog.id)).where(
            AuditLog.action == "login_failure", AuditLog.ip == ip, AuditLog.created_at >= since,
        )
    ).scalar() or 0


def login_blocked(db, email: str, ip: str | None) -> str | None:
    """'email' or 'ip' if this login attempt must be refused, else None."""
    if failures_for_email(db, email) >= MAX_FAILURES_PER_EMAIL:
        return "email"
    if failures_for_ip(db, ip) >= MAX_FAILURES_PER_IP:
        return "ip"
    return None
