"""Who may do what in a group, and with which books.

Shared by the groups router and the books router so the rules live in one place.

Groups
  * Only the owner and members can see a group; anyone else gets 404, so other
    groups are never revealed.
  * The owner has every permission. Members have per-member flags:
    can_create (add group books), can_update (edit group books) and
    can_assign (assign group books to a member).
  * Only the owner can rename/delete the group or manage its members.

Books (the shared main resource)
  * Catalogue book  (no owner, no group: all books that existed before this
    feature): every signed-in user can view it; only admins can change it.
  * Personal book   (owner_id set): only its owner (and admins) can view/change it.
  * Group book      (group_id set): group members can view it; editing needs
    can_update, assigning needs can_assign, deleting is for the group owner.
  * Admins can view and manage every book.
  * A book hidden by a moderator (is_hidden) is visible only to admins and,
    for a personal book, to its owner.
"""

from dataclasses import dataclass

from fastapi import HTTPException, status
from sqlalchemy import and_, or_, select

from core.rbac import GroupPermission, is_admin
from models.book import Book
from models.group import Group, GroupMember
from models.user import User

GROUP_NOT_FOUND = "Group not found"


# ---------------------------------------------------------------------------
# Groups
# ---------------------------------------------------------------------------
@dataclass
class GroupAccess:
    group: Group
    user: User
    member: GroupMember | None      # None for the owner (and for admins acting as admin)

    @property
    def is_owner(self) -> bool:
        return self.group.owner_id == self.user.id

    def can(self, permission: GroupPermission | str) -> bool:
        key = permission.value if isinstance(permission, GroupPermission) else permission
        return self.is_owner or bool(getattr(self.member, key, False))


def membership(db, group: Group, user: User) -> GroupAccess | None:
    """The user's access to a group, or None if they are neither owner nor member."""
    if group.owner_id == user.id:
        return GroupAccess(group, user, None)
    member = db.execute(
        select(GroupMember).where(GroupMember.group_id == group.id, GroupMember.user_id == user.id)
    ).scalar_one_or_none()
    return GroupAccess(group, user, member) if member is not None else None


def get_group_access(db, group_id: int, user: User) -> GroupAccess:
    """The caller's access to a group; 404 unless they are the owner or a member."""
    group = db.get(Group, group_id)
    access = membership(db, group, user) if group is not None else None
    if access is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, GROUP_NOT_FOUND)
    return access


def require_owner(access: GroupAccess) -> None:
    if not access.is_owner:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Only the group owner can do this")


def require_permission(access: GroupAccess, permission: GroupPermission | str, action: str) -> None:
    if not access.can(permission):
        raise HTTPException(status.HTTP_403_FORBIDDEN, f"You do not have permission to {action}")


def is_in_group(db, group: Group, user_id: int) -> bool:
    if group.owner_id == user_id:
        return True
    return db.execute(
        select(GroupMember.id).where(GroupMember.group_id == group.id, GroupMember.user_id == user_id)
    ).first() is not None


def check_assignee(db, group: Group, assigned_to_id: int | None) -> None:
    if assigned_to_id is not None and not is_in_group(db, group, assigned_to_id):
        raise HTTPException(422, "A book can only be assigned to a member of its group")


# ---------------------------------------------------------------------------
# Books
# ---------------------------------------------------------------------------
@dataclass
class BookPermissions:
    can_view: bool = False
    can_edit: bool = False
    can_delete: bool = False
    can_assign: bool = False


def book_permissions(db, book: Book, user: User) -> BookPermissions:
    if is_admin(user):
        return BookPermissions(True, True, True, book.group_id is not None)
    if book.is_hidden and book.owner_id != user.id:
        return BookPermissions()                   # moderated: only admins (and its owner) see it
    if book.group_id is not None:
        group = db.get(Group, book.group_id)
        access = membership(db, group, user) if group is not None else None
        if access is None:
            return BookPermissions()
        return BookPermissions(
            can_view=True,
            can_edit=access.can(GroupPermission.UPDATE),
            can_delete=access.is_owner,
            can_assign=access.can(GroupPermission.ASSIGN),
        )
    if book.owner_id is not None:
        mine = book.owner_id == user.id
        return BookPermissions(can_view=mine, can_edit=mine, can_delete=mine)
    return BookPermissions(can_view=True)          # catalogue: read-only for non-admins


def visible_books_filter(user: User):
    """SQL condition selecting the books a user may see (None = everything, for admins)."""
    if is_admin(user):
        return None
    member_of = select(GroupMember.group_id).where(GroupMember.user_id == user.id)
    owner_of = select(Group.id).where(Group.owner_id == user.id)
    return or_(
        Book.owner_id == user.id,                                   # my personal books (even hidden)
        and_(
            Book.is_hidden.is_(False),                              # hidden by a moderator: admins only
            or_(
                and_(Book.owner_id.is_(None), Book.group_id.is_(None)),   # catalogue
                Book.group_id.in_(member_of),                             # my groups' books
                Book.group_id.in_(owner_of),
            ),
        ),
    )
