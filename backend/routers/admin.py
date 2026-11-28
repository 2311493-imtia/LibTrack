"""Admin dashboard API (/api/admin). Every route requires the admin role,
checked against the database on every request (core.deps.require_admin).

Rules:
  * An admin cannot change their own role, and cannot ban themselves or
    another admin.
  * Banning revokes all of the user's sessions; banned users are also refused
    on every request, so they lose access immediately.
  * Every admin action, including each CSV export, is written to the audit log.
"""

from datetime import datetime, timedelta
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response, status
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from core.audit import log_event
from core.csv_export import MAX_EXPORT_ROWS, csv_response
from core.deps import require_admin
from core.rbac import Permission, Role, is_admin, require_permission
from core.rate_limit import MAX_FAILURES_PER_EMAIL, MAX_FAILURES_PER_IP, failures_for_email, failures_for_ip
from core.sessions import is_session_active, list_active_sessions, revoke_session, revoke_user_sessions
from database import get_db
from models.audit_log import AuditLog
from models.book import Book
from models.group import Group, GroupMember
from models.session import UserSession
from models.user import User, utcnow
from routers.books import book_out, delete_book_record
from routers.groups import delete_group_record
from schemas.admin import (
    AdminGroup,
    AdminStats,
    AdminUser,
    AuditEntry,
    AuditPage,
    AdminGroupRow,
    BookPage,
    BulkBanRequest,
    BulkDeleteResponse,
    GroupPage,
    IdsRequest,
    BulkResponse,
    BulkResult,
    FailedLoginCount,
    ReasonRequest,
    RevokedCount,
    RoleChange,
    SecurityOverview,
    UserDetail,
    UserPage,
)
from schemas.book import BookResponse
from schemas.session import SessionRead

router = APIRouter(prefix="/api/admin", tags=["admin"], dependencies=[Depends(require_admin)])

# Per-area permissions (core/rbac.py). require_admin above already guards the
# whole router; these make each route's required permission explicit.
USERS = [Depends(require_permission(Permission.MANAGE_USERS))]
CONTENT = [Depends(require_permission(Permission.MODERATE_CONTENT))]
AUDIT = [Depends(require_permission(Permission.VIEW_AUDIT))]
EXPORT = [Depends(require_permission(Permission.EXPORT_DATA))]

Limit = Query(20, ge=1, le=100)
Offset = Query(0, ge=0)


# ---------------------------------------------------------------------------
# Shared filters (used by both the lists and the CSV exports)
# ---------------------------------------------------------------------------
def _users_query(db: Session, q: str, role: str | None, status_: str | None):
    query = db.query(User)
    if q:
        pattern = f"%{q.strip()}%"
        query = query.filter(or_(User.email.ilike(pattern), User.name.ilike(pattern)))
    if role:
        query = query.filter(User.role == role)
    if status_ == "banned":
        query = query.filter(User.is_banned.is_(True))
    elif status_ == "active":
        query = query.filter(User.is_banned.is_(False))
    return query


def _books_query(db: Session, q: str, scope: str | None, hidden: bool | None):
    query = db.query(Book)
    if q:
        pattern = f"%{q.strip()}%"
        query = query.filter(or_(Book.title.ilike(pattern), Book.author.ilike(pattern), Book.isbn.ilike(pattern)))
    if scope == "catalogue":
        query = query.filter(Book.owner_id.is_(None), Book.group_id.is_(None))
    elif scope == "personal":
        query = query.filter(Book.owner_id.is_not(None))
    elif scope == "group":
        query = query.filter(Book.group_id.is_not(None))
    if hidden is not None:
        query = query.filter(Book.is_hidden.is_(hidden))
    return query


def _audit_query(db: Session, action, actor_id, target_type, target_id, ip, q, date_from, date_to):
    query = db.query(AuditLog, User.email).outerjoin(User, User.id == AuditLog.actor_id)
    if action:
        query = query.filter(AuditLog.action == action)
    if actor_id is not None:
        query = query.filter(AuditLog.actor_id == actor_id)
    if target_type:
        query = query.filter(AuditLog.target_type == target_type)
    if target_id:
        query = query.filter(AuditLog.target_id == target_id)
    if ip:
        query = query.filter(AuditLog.ip == ip)
    if q:
        pattern = f"%{q.strip()}%"
        query = query.filter(or_(AuditLog.action.ilike(pattern), AuditLog.ip.ilike(pattern),
                                 AuditLog.user_agent.ilike(pattern), User.email.ilike(pattern)))
    if date_from:
        query = query.filter(AuditLog.created_at >= date_from)
    if date_to:
        query = query.filter(AuditLog.created_at <= date_to)
    return query


def _entry(log: AuditLog, actor_email: str | None) -> AuditEntry:
    return AuditEntry(id=log.id, created_at=log.created_at, action=log.action, actor_id=log.actor_id,
                      actor_email=actor_email, target_type=log.target_type, target_id=log.target_id,
                      ip=log.ip, user_agent=log.user_agent, details=log.details)


def _get_user(db: Session, user_id: int) -> User:
    user = db.get(User, user_id)
    if user is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "User not found")
    return user


# ---------------------------------------------------------------------------
# Overview
# ---------------------------------------------------------------------------
@router.get("/stats", response_model=AdminStats, dependencies=AUDIT)
def stats(db: Session = Depends(get_db)):
    now = utcnow()
    week_ago = now - timedelta(days=7)
    # books.created_at is a naive local timestamp (midterm schema), so compare naively.
    week_ago_local = datetime.now() - timedelta(days=7)
    count = lambda q: db.execute(q).scalar() or 0
    return AdminStats(
        total_users=count(select(func.count(User.id))),
        admins=count(select(func.count(User.id)).where(User.role == Role.ADMIN.value)),
        banned_users=count(select(func.count(User.id)).where(User.is_banned.is_(True))),
        new_users_7d=count(select(func.count(User.id)).where(User.created_at >= week_ago)),
        total_books=count(select(func.count(Book.id))),
        hidden_books=count(select(func.count(Book.id)).where(Book.is_hidden.is_(True))),
        new_books_7d=count(select(func.count(Book.id)).where(Book.created_at >= week_ago_local)),
        total_groups=count(select(func.count(Group.id))),
        new_groups_7d=count(select(func.count(Group.id)).where(Group.created_at >= week_ago)),
        active_sessions=count(select(func.count(UserSession.id)).where(
            UserSession.revoked_at.is_(None), UserSession.expires_at > now)),
        failed_logins_24h=count(select(func.count(AuditLog.id)).where(
            AuditLog.action == "login_failure", AuditLog.created_at >= now - timedelta(hours=24))),
    )


# ---------------------------------------------------------------------------
# Users
# ---------------------------------------------------------------------------
@router.get("/users", response_model=UserPage, dependencies=USERS)
def list_users(q: str = Query("", max_length=100), role: Literal["user", "admin"] | None = None,
               status_: Literal["active", "banned"] | None = Query(None, alias="status"),
               limit: int = Limit, offset: int = Offset, db: Session = Depends(get_db)):
    query = _users_query(db, q, role, status_)
    total = query.count()
    users = query.order_by(User.created_at.desc(), User.id.desc()).offset(offset).limit(limit).all()
    return UserPage(items=[AdminUser.model_validate(u) for u in users], total=total, limit=limit, offset=offset)


@router.get("/users/{user_id}", response_model=UserDetail, dependencies=USERS)
def user_detail(user_id: int, admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    user = _get_user(db, user_id)
    books = db.query(Book).filter(Book.owner_id == user.id).order_by(Book.created_at.desc()).all()
    owned = db.query(Group).filter(Group.owner_id == user.id).all()
    member_of = (db.query(Group).join(GroupMember, GroupMember.group_id == Group.id)
                 .filter(GroupMember.user_id == user.id).all())
    groups = ([AdminGroup(id=g.id, name=g.name, role="owner", created_at=g.created_at) for g in owned]
              + [AdminGroup(id=g.id, name=g.name, role="member", created_at=g.created_at) for g in member_of])
    activity = (_audit_query(db, None, None, None, None, None, None, None, None)
                .filter(or_(AuditLog.actor_id == user.id,
                            (AuditLog.target_type == "user") & (AuditLog.target_id == str(user.id))))
                .order_by(AuditLog.created_at.desc(), AuditLog.id.desc()).limit(50).all())
    return UserDetail(
        user=AdminUser.model_validate(user),
        books=[book_out(db, b, admin) for b in books],
        groups=groups,
        sessions=[SessionRead.model_validate(s) for s in list_active_sessions(db, user.id)],
        activity=[_entry(log, email) for log, email in activity],
    )


def _ban(db: Session, admin: User, target: User, reason: str, request: Request) -> str | None:
    """Ban a user. Returns an error message instead of raising (shared with bulk)."""
    if target.id == admin.id:
        return "You cannot ban yourself"
    if is_admin(target):
        return "Admins cannot be banned"
    if target.is_banned:
        return "User is already banned"
    target.is_banned = True
    target.ban_reason = reason
    target.banned_at = utcnow()
    revoked = revoke_user_sessions(db, target.id, "banned", actor_id=admin.id, request=request)
    log_event(db, "user_banned", request=request, actor_id=admin.id, target_type="user", target_id=target.id,
              details={"user_id": target.id, "email": target.email, "reason": reason, "sessions_revoked": revoked})
    return None


def _unban(db: Session, admin: User, target: User, reason: str, request: Request) -> str | None:
    if not target.is_banned:
        return "User is not banned"
    previous = target.ban_reason
    target.is_banned = False
    target.ban_reason = None
    target.banned_at = None
    log_event(db, "user_unbanned", request=request, actor_id=admin.id, target_type="user", target_id=target.id,
              details={"user_id": target.id, "email": target.email, "reason": reason, "previous_reason": previous})
    return None


@router.post("/users/{user_id}/ban", response_model=AdminUser, dependencies=USERS)
def ban_user(user_id: int, body: ReasonRequest, request: Request, admin: User = Depends(require_admin),
             db: Session = Depends(get_db)):
    target = _get_user(db, user_id)
    error = _ban(db, admin, target, body.reason, request)
    if error:
        raise HTTPException(status.HTTP_409_CONFLICT if "already" in error else status.HTTP_403_FORBIDDEN, error)
    db.commit()
    db.refresh(target)
    return AdminUser.model_validate(target)


@router.post("/users/{user_id}/unban", response_model=AdminUser, dependencies=USERS)
def unban_user(user_id: int, body: ReasonRequest, request: Request, admin: User = Depends(require_admin),
               db: Session = Depends(get_db)):
    target = _get_user(db, user_id)
    error = _unban(db, admin, target, body.reason, request)
    if error:
        raise HTTPException(status.HTTP_409_CONFLICT, error)
    db.commit()
    db.refresh(target)
    return AdminUser.model_validate(target)


@router.post("/users/bulk", response_model=BulkResponse, dependencies=USERS)
def bulk_ban(body: BulkBanRequest, request: Request, admin: User = Depends(require_admin),
             db: Session = Depends(get_db)):
    """Ban or unban many users at once. Each user is checked with the same rules;
    users that cannot be changed are reported, not silently skipped."""
    action = _ban if body.action == "ban" else _unban
    results = []
    for user_id in body.user_ids:
        target = db.get(User, user_id)
        error = "User not found" if target is None else action(db, admin, target, body.reason, request)
        results.append(BulkResult(user_id=user_id, ok=error is None, detail=error or f"{body.action}ned"))
    db.commit()
    ok = sum(r.ok for r in results)
    return BulkResponse(action=body.action, succeeded=ok, failed=len(results) - ok, results=results)


@router.patch("/users/{user_id}/role", response_model=AdminUser, dependencies=USERS)
def change_role(user_id: int, body: RoleChange, request: Request, admin: User = Depends(require_admin),
                db: Session = Depends(get_db)):
    target = _get_user(db, user_id)
    if target.id == admin.id:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "You cannot change your own role")
    if target.role == body.role:
        return AdminUser.model_validate(target)
    if body.role == Role.ADMIN.value and target.is_banned:
        raise HTTPException(status.HTTP_409_CONFLICT, "Unban the user before making them an admin")
    old_role = target.role
    target.role = body.role
    log_event(db, "role_changed", request=request, actor_id=admin.id, target_type="user", target_id=target.id,
              details={"user_id": target.id, "email": target.email, "old_role": old_role, "new_role": body.role})
    db.commit()
    db.refresh(target)
    return AdminUser.model_validate(target)


@router.post("/users/{user_id}/sessions/revoke", response_model=RevokedCount, dependencies=USERS)
def revoke_all_user_sessions(user_id: int, request: Request, admin: User = Depends(require_admin),
                             db: Session = Depends(get_db)):
    target = _get_user(db, user_id)
    revoked = revoke_user_sessions(db, target.id, "admin", actor_id=admin.id, request=request)
    db.commit()
    return RevokedCount(revoked=revoked)


@router.delete("/sessions/{session_id}", status_code=status.HTTP_204_NO_CONTENT, dependencies=USERS)
def revoke_one_session(session_id: int, request: Request, admin: User = Depends(require_admin),
                       db: Session = Depends(get_db)):
    session = db.get(UserSession, session_id)
    if session is None or not is_session_active(session):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Session not found")
    revoke_session(db, session, "admin", actor_id=admin.id, request=request)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


# ---------------------------------------------------------------------------
# Content moderation (books, the main resource)
# ---------------------------------------------------------------------------
@router.get("/books", response_model=BookPage, dependencies=CONTENT)
def list_books(q: str = Query("", max_length=100),
               scope: Literal["catalogue", "personal", "group"] | None = None,
               hidden: bool | None = None, limit: int = Limit, offset: int = Offset,
               admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    query = _books_query(db, q, scope, hidden)
    total = query.count()
    books = query.order_by(Book.created_at.desc(), Book.id.desc()).offset(offset).limit(limit).all()
    return BookPage(items=[book_out(db, b, admin) for b in books], total=total, limit=limit, offset=offset)


def _get_book(db: Session, book_id: int) -> Book:
    book = db.get(Book, book_id)
    if book is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Book not found")
    return book


@router.post("/books/{book_id}/hide", response_model=BookResponse, dependencies=CONTENT)
def hide_book(book_id: int, body: ReasonRequest, request: Request, admin: User = Depends(require_admin),
              db: Session = Depends(get_db)):
    """Hide a book from everyone except admins (and the owner of a personal book).
    Deleting a book is done with DELETE /api/books/{id}, which admins may use on any book."""
    book = _get_book(db, book_id)
    book.is_hidden = True
    book.hidden_reason = body.reason
    log_event(db, "book_hidden", request=request, actor_id=admin.id, target_type="book", target_id=book.id,
              details={"book_id": book.id, "title": book.title, "reason": body.reason})
    db.commit()
    db.refresh(book)
    return book_out(db, book, admin)


@router.post("/books/{book_id}/unhide", response_model=BookResponse, dependencies=CONTENT)
def unhide_book(book_id: int, body: ReasonRequest, request: Request, admin: User = Depends(require_admin),
                db: Session = Depends(get_db)):
    book = _get_book(db, book_id)
    book.is_hidden = False
    book.hidden_reason = None
    log_event(db, "book_unhidden", request=request, actor_id=admin.id, target_type="book", target_id=book.id,
              details={"book_id": book.id, "title": book.title, "reason": body.reason})
    db.commit()
    db.refresh(book)
    return book_out(db, book, admin)


@router.post("/books/bulk-delete", response_model=BulkDeleteResponse, dependencies=CONTENT)
def bulk_delete_books(body: IdsRequest, request: Request, admin: User = Depends(require_admin),
                      db: Session = Depends(get_db)):
    """Delete one or many books (each deletion is audited)."""
    deleted, missing = [], []
    for book_id in body.ids:
        book = db.get(Book, book_id)
        if book is None:
            missing.append(book_id)
            continue
        delete_book_record(db, book, admin.id, request)
        deleted.append(book_id)
    db.commit()
    return BulkDeleteResponse(deleted=deleted, not_found=missing)


@router.get("/groups", response_model=GroupPage, dependencies=CONTENT)
def list_groups(q: str = Query("", max_length=100), owner_id: int | None = None,
                limit: int = Limit, offset: int = Offset, db: Session = Depends(get_db)):
    """All groups, with name/owner search and filters."""
    query = db.query(Group, User).join(User, User.id == Group.owner_id)
    if q:
        pattern = f"%{q.strip()}%"
        query = query.filter(or_(Group.name.ilike(pattern), User.email.ilike(pattern), User.name.ilike(pattern)))
    if owner_id is not None:
        query = query.filter(Group.owner_id == owner_id)
    total = query.count()
    rows = query.order_by(Group.created_at.desc(), Group.id.desc()).offset(offset).limit(limit).all()
    ids = [g.id for g, _ in rows]
    members = dict(db.execute(select(GroupMember.group_id, func.count(GroupMember.id))
                              .where(GroupMember.group_id.in_(ids)).group_by(GroupMember.group_id)).all()) if ids else {}
    books = dict(db.execute(select(Book.group_id, func.count(Book.id))
                            .where(Book.group_id.in_(ids)).group_by(Book.group_id)).all()) if ids else {}
    return GroupPage(
        items=[AdminGroupRow(id=g.id, name=g.name, owner_id=u.id, owner_email=u.email,
                             member_count=members.get(g.id, 0) + 1, book_count=books.get(g.id, 0),
                             created_at=g.created_at) for g, u in rows],
        total=total, limit=limit, offset=offset,
    )


@router.delete("/groups/{group_id}", status_code=status.HTTP_204_NO_CONTENT, dependencies=CONTENT)
def delete_any_group(group_id: int, request: Request, admin: User = Depends(require_admin),
                     db: Session = Depends(get_db)):
    """Moderation: delete any group. Its books are kept (they become the owner's personal books)."""
    group = db.get(Group, group_id)
    if group is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Group not found")
    delete_group_record(db, group, admin.id, request)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("/groups/bulk-delete", response_model=BulkDeleteResponse, dependencies=CONTENT)
def bulk_delete_groups(body: IdsRequest, request: Request, admin: User = Depends(require_admin),
                       db: Session = Depends(get_db)):
    deleted, missing = [], []
    for group_id in body.ids:
        group = db.get(Group, group_id)
        if group is None:
            missing.append(group_id)
            continue
        delete_group_record(db, group, admin.id, request)
        deleted.append(group_id)
    db.commit()
    return BulkDeleteResponse(deleted=deleted, not_found=missing)


# ---------------------------------------------------------------------------
# Audit log and security
# ---------------------------------------------------------------------------
@router.get("/audit-logs", response_model=AuditPage, dependencies=AUDIT)
def audit_logs(action: str | None = Query(None, max_length=50), actor_id: int | None = None,
               target_type: str | None = Query(None, max_length=50), target_id: str | None = Query(None, max_length=64),
               ip: str | None = Query(None, max_length=45), q: str = Query("", max_length=100),
               date_from: datetime | None = None, date_to: datetime | None = None,
               limit: int = Limit, offset: int = Offset, db: Session = Depends(get_db)):
    query = _audit_query(db, action, actor_id, target_type, target_id, ip, q, date_from, date_to)
    total = query.count()
    rows = query.order_by(AuditLog.created_at.desc(), AuditLog.id.desc()).offset(offset).limit(limit).all()
    return AuditPage(items=[_entry(log, email) for log, email in rows], total=total, limit=limit, offset=offset)


@router.get("/security", response_model=SecurityOverview, dependencies=AUDIT)
def security(hours: int = Query(24, ge=1, le=720), db: Session = Depends(get_db)):
    """Failed logins grouped by IP and by attempted account, plus token-reuse alerts."""
    since = utcnow() - timedelta(hours=hours)
    failure = (AuditLog.action == "login_failure", AuditLog.created_at >= since)
    email_expr = AuditLog.details["email"].as_string()

    def grouped(key_expr, is_blocked):
        rows = db.execute(
            select(key_expr, func.count(AuditLog.id), func.max(AuditLog.created_at))
            .where(*failure).group_by(key_expr).order_by(func.count(AuditLog.id).desc()).limit(20)
        ).all()
        return [FailedLoginCount(key=k, failures=n, last_attempt=last, blocked_now=is_blocked(k))
                for k, n, last in rows]

    reuse = (_audit_query(db, "refresh_token_reuse", None, None, None, None, None, None, None)
             .order_by(AuditLog.created_at.desc()).limit(20).all())
    count = lambda *cond: db.execute(select(func.count(AuditLog.id)).where(*cond)).scalar() or 0
    return SecurityOverview(
        window_hours=hours,
        failed_logins=count(*failure),
        rate_limited_attempts=count(AuditLog.action == "login_rate_limited", AuditLog.created_at >= since),
        by_ip=grouped(AuditLog.ip, lambda ip: failures_for_ip(db, ip) >= MAX_FAILURES_PER_IP),
        by_account=grouped(email_expr,
                           lambda e: bool(e) and failures_for_email(db, e) >= MAX_FAILURES_PER_EMAIL),
        recent_token_reuse=[_entry(log, email) for log, email in reuse],
        banned_users=db.execute(select(func.count(User.id)).where(User.is_banned.is_(True))).scalar() or 0,
    )


# ---------------------------------------------------------------------------
# CSV exports (same filters as the lists; each export is audited)
# ---------------------------------------------------------------------------
def _audit_export(db: Session, request: Request, admin: User, kind: str, filters: dict, rows: int) -> None:
    log_event(db, "export", request=request, actor_id=admin.id, target_type="export", target_id=kind,
              details={"export": kind, "rows": rows,
                       "filters": {k: (v.isoformat() if isinstance(v, datetime) else v)
                                   for k, v in filters.items() if v not in (None, "")}})
    db.commit()


@router.get("/export/users.csv", dependencies=EXPORT)
def export_users(request: Request, q: str = Query("", max_length=100),
                 role: Literal["user", "admin"] | None = None,
                 status_: Literal["active", "banned"] | None = Query(None, alias="status"),
                 admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    users = _users_query(db, q, role, status_).order_by(User.id).limit(MAX_EXPORT_ROWS).all()
    _audit_export(db, request, admin, "users", {"q": q, "role": role, "status": status_}, len(users))
    return csv_response(
        "users.csv",
        ["id", "email", "name", "role", "is_banned", "ban_reason", "banned_at", "created_at"],
        ([u.id, u.email, u.name, u.role, u.is_banned, u.ban_reason, u.banned_at, u.created_at] for u in users),
    )


@router.get("/export/books.csv", dependencies=EXPORT)
def export_books(request: Request, q: str = Query("", max_length=100),
                 scope: Literal["catalogue", "personal", "group"] | None = None, hidden: bool | None = None,
                 admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    books = _books_query(db, q, scope, hidden).order_by(Book.id).limit(MAX_EXPORT_ROWS).all()
    _audit_export(db, request, admin, "books", {"q": q, "scope": scope, "hidden": hidden}, len(books))
    return csv_response(
        "books.csv",
        ["id", "title", "author", "isbn", "category", "publisher", "published_year", "total_copies",
         "available_copies", "owner_id", "group_id", "assigned_to_id", "is_hidden", "hidden_reason", "created_at"],
        ([b.id, b.title, b.author, b.isbn, b.category, b.publisher, b.published_year, b.total_copies,
          b.available_copies, b.owner_id, b.group_id, b.assigned_to_id, b.is_hidden, b.hidden_reason, b.created_at]
         for b in books),
    )


@router.get("/export/audit-logs.csv", dependencies=EXPORT)
def export_audit_logs(request: Request, action: str | None = Query(None, max_length=50), actor_id: int | None = None,
                      target_type: str | None = Query(None, max_length=50),
                      target_id: str | None = Query(None, max_length=64), ip: str | None = Query(None, max_length=45),
                      q: str = Query("", max_length=100), date_from: datetime | None = None,
                      date_to: datetime | None = None,
                      admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    rows = (_audit_query(db, action, actor_id, target_type, target_id, ip, q, date_from, date_to)
            .order_by(AuditLog.created_at.desc(), AuditLog.id.desc()).limit(MAX_EXPORT_ROWS).all())
    _audit_export(db, request, admin, "audit_logs",
                  {"action": action, "actor_id": actor_id, "target_type": target_type, "target_id": target_id,
                   "ip": ip, "q": q, "date_from": date_from, "date_to": date_to}, len(rows))
    return csv_response(
        "audit_logs.csv",
        ["id", "created_at", "action", "actor_id", "actor_email", "target_type", "target_id", "ip",
         "user_agent", "details"],
        ([log.id, log.created_at, log.action, log.actor_id, email, log.target_type, log.target_id, log.ip,
          log.user_agent, log.details] for log, email in rows),
    )
