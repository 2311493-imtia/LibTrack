"""Shared groups: groups, members and the group's shared books.

Permission rules (all enforced on the server, see core/group_access.py):
  * Only the owner and members can see a group. Anyone else gets 404, so the
    existence and contents of other groups are never revealed.
  * Members can view the group, its members and its books.
  * Books are the shared resource: creating, editing and assigning group books
    happen through /api/books and need can_create / can_update / can_assign.
  * Only the owner can rename or delete the group and manage its members.
  * Deleting a group never deletes books: its books become the owner's
    personal books.
"""

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from sqlalchemy import func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from core.audit import log_event
from core.deps import get_current_user
from core.email import normalize_email_for_lookup
from core.group_access import GroupAccess, get_group_access, is_in_group, require_owner
from core.rbac import GroupPermission, is_admin
from database import get_db
from models.book import Book
from models.group import Group, GroupMember
from models.user import User
from routers.books import book_out
from schemas.book import BookResponse
from schemas.group import (
    GroupCreate,
    GroupDetail,
    GroupRename,
    GroupSummary,
    MemberAdd,
    MemberRead,
    MemberUpdate,
    MyPermissions,
    UserBrief,
)

router = APIRouter(prefix="/api/groups", tags=["groups"])


# ---------------------------------------------------------------------------
# Response builders
# ---------------------------------------------------------------------------
def _brief(user: User | None) -> UserBrief | None:
    return UserBrief.model_validate(user) if user is not None else None


def _detail(db: Session, access: GroupAccess) -> GroupDetail:
    group = access.group
    rows = db.execute(
        select(GroupMember, User)
        .join(User, User.id == GroupMember.user_id)
        .where(GroupMember.group_id == group.id)
        .order_by(GroupMember.added_at, GroupMember.id)
    ).all()
    members = [
        MemberRead(user=_brief(u), can_create=m.can_create, can_update=m.can_update,
                   can_assign=m.can_assign, added_at=m.added_at)
        for m, u in rows
    ]
    return GroupDetail(
        id=group.id,
        name=group.name,
        created_at=group.created_at,
        owner=_brief(db.get(User, group.owner_id)),
        members=members,
        my_permissions=MyPermissions(
            is_owner=access.is_owner,
            can_create=access.can(GroupPermission.CREATE),
            can_update=access.can(GroupPermission.UPDATE),
            can_assign=access.can(GroupPermission.ASSIGN),
        ),
    )


# ---------------------------------------------------------------------------
# Groups
# ---------------------------------------------------------------------------
@router.get("", response_model=list[GroupSummary])
def list_my_groups(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Groups the current user owns or is a member of, newest first."""
    member_of = select(GroupMember.group_id).where(GroupMember.user_id == user.id)
    groups = db.execute(
        select(Group)
        .where(or_(Group.owner_id == user.id, Group.id.in_(member_of)))
        .order_by(Group.created_at.desc(), Group.id.desc())
    ).scalars().all()
    if not groups:
        return []
    ids = [g.id for g in groups]
    counts = dict(db.execute(
        select(GroupMember.group_id, func.count(GroupMember.id))
        .where(GroupMember.group_id.in_(ids))
        .group_by(GroupMember.group_id)
    ).all())
    owners = {u.id: u for u in db.execute(
        select(User).where(User.id.in_({g.owner_id for g in groups}))
    ).scalars()}
    return [
        GroupSummary(id=g.id, name=g.name, created_at=g.created_at, owner=_brief(owners[g.owner_id]),
                     is_owner=g.owner_id == user.id, member_count=counts.get(g.id, 0) + 1)
        for g in groups
    ]


@router.post("", response_model=GroupDetail, status_code=status.HTTP_201_CREATED)
def create_group(body: GroupCreate, request: Request, user: User = Depends(get_current_user),
                 db: Session = Depends(get_db)):
    """Create a group; the creator becomes its owner."""
    group = Group(name=body.name, owner_id=user.id)
    db.add(group)
    db.flush()
    log_event(db, "group_created", request=request, actor_id=user.id, target_type="group",
              target_id=group.id, details={"group_id": group.id, "name": group.name})
    db.commit()
    db.refresh(group)
    return _detail(db, GroupAccess(group, user, None))


@router.get("/{group_id}", response_model=GroupDetail)
def get_group(group_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return _detail(db, get_group_access(db, group_id, user))


@router.patch("/{group_id}", response_model=GroupDetail)
def rename_group(group_id: int, body: GroupRename, request: Request,
                 user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    access = get_group_access(db, group_id, user)
    require_owner(access)
    old_name = access.group.name
    access.group.name = body.name
    log_event(db, "group_renamed", request=request, actor_id=user.id, target_type="group",
              target_id=group_id, details={"group_id": group_id, "old_name": old_name, "name": body.name})
    db.commit()
    db.refresh(access.group)
    return _detail(db, access)


def delete_group_record(db: Session, group: Group, actor_id: int, request: Request) -> int:
    """Delete a group and audit it (caller commits). Its books are never deleted:
    they become the owner's personal books. Returns how many books were kept."""
    group_id, name = group.id, group.name
    moved = db.query(Book).filter(Book.group_id == group_id).update(
        {Book.group_id: None, Book.owner_id: group.owner_id, Book.assigned_to_id: None},
        synchronize_session=False,
    )
    db.query(GroupMember).filter(GroupMember.group_id == group_id).delete(synchronize_session=False)
    db.delete(group)
    log_event(db, "group_deleted", request=request, actor_id=actor_id, target_type="group",
              target_id=group_id, details={"group_id": group_id, "name": name, "books_kept": moved})
    return moved


@router.delete("/{group_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_group(group_id: int, request: Request, user: User = Depends(get_current_user),
                 db: Session = Depends(get_db)):
    """Delete the group. Its books are kept and become the owner's personal books."""
    access = get_group_access(db, group_id, user)
    require_owner(access)
    delete_group_record(db, access.group, user.id, request)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


# ---------------------------------------------------------------------------
# Group books (the shared main resource)
# ---------------------------------------------------------------------------
@router.get("/{group_id}/books", response_model=list[BookResponse])
def list_group_books(group_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """The group's shared books (members only). Create/edit/assign via /api/books."""
    access = get_group_access(db, group_id, user)
    query = db.query(Book).filter(Book.group_id == access.group.id)
    if not is_admin(user):
        query = query.filter(Book.is_hidden.is_(False))      # moderated books: admins only
    return [book_out(db, b, user) for b in query.order_by(Book.created_at.desc()).all()]


# ---------------------------------------------------------------------------
# Members (owner only)
# ---------------------------------------------------------------------------
@router.post("/{group_id}/members", response_model=GroupDetail, status_code=status.HTTP_201_CREATED)
def add_member(group_id: int, body: MemberAdd, request: Request,
               user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    access = get_group_access(db, group_id, user)
    require_owner(access)
    new_user = db.execute(
        select(User).where(User.email == normalize_email_for_lookup(body.email))
    ).scalar_one_or_none()
    if new_user is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "No user with that email")
    if new_user.id == access.group.owner_id:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "The owner is already part of the group")
    if is_in_group(db, access.group, new_user.id):
        raise HTTPException(status.HTTP_409_CONFLICT, "User is already a member")
    db.add(GroupMember(group_id=group_id, user_id=new_user.id, can_create=body.can_create,
                       can_update=body.can_update, can_assign=body.can_assign))
    try:
        db.flush()
    except IntegrityError:          # concurrent add of the same member
        db.rollback()
        raise HTTPException(status.HTTP_409_CONFLICT, "User is already a member")
    log_event(db, "group_member_added", request=request, actor_id=user.id, target_type="group",
              target_id=group_id, details={"group_id": group_id, "user_id": new_user.id,
                                           "can_create": body.can_create, "can_update": body.can_update,
                                           "can_assign": body.can_assign})
    db.commit()
    return _detail(db, access)


def _get_member(db: Session, group_id: int, member_user_id: int) -> GroupMember:
    member = db.execute(
        select(GroupMember).where(GroupMember.group_id == group_id, GroupMember.user_id == member_user_id)
    ).scalar_one_or_none()
    if member is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Member not found")
    return member


@router.patch("/{group_id}/members/{member_user_id}", response_model=GroupDetail)
def update_member(group_id: int, member_user_id: int, body: MemberUpdate, request: Request,
                  user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    access = get_group_access(db, group_id, user)
    require_owner(access)
    member = _get_member(db, group_id, member_user_id)
    changes = body.model_dump(exclude_none=True)
    for field, value in changes.items():
        setattr(member, field, value)
    if changes:
        log_event(db, "group_member_updated", request=request, actor_id=user.id, target_type="group",
                  target_id=group_id, details={"group_id": group_id, "user_id": member_user_id, **changes})
    db.commit()
    return _detail(db, access)


@router.delete("/{group_id}/members/{member_user_id}", status_code=status.HTTP_204_NO_CONTENT)
def remove_member(group_id: int, member_user_id: int, request: Request,
                  user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    access = get_group_access(db, group_id, user)
    require_owner(access)
    member = _get_member(db, group_id, member_user_id)
    # A removed member can no longer hold assignments in this group.
    db.query(Book).filter(
        Book.group_id == group_id, Book.assigned_to_id == member_user_id
    ).update({Book.assigned_to_id: None}, synchronize_session=False)
    db.delete(member)
    log_event(db, "group_member_removed", request=request, actor_id=user.id, target_type="group",
              target_id=group_id, details={"group_id": group_id, "user_id": member_user_id})
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
