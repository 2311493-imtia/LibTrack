"""Role-based access control: the one place that defines roles and permissions.

Roles are stored in the database (users.role) and checked on the server for
every request. Routes declare what they need with a dependency:

    @router.get("/users", dependencies=[Depends(require_permission(Permission.MANAGE_USERS))])

Inside a shared group, members have their own fine-grained permissions
(GroupPermission); the group owner always has all of them.
"""

from enum import Enum

from fastapi import Depends, HTTPException, status


class Role(str, Enum):
    USER = "user"
    ADMIN = "admin"


class Permission(str, Enum):
    """Application-wide permissions granted by role."""

    ACCESS_ADMIN = "access_admin"            # open the admin dashboard
    MANAGE_USERS = "manage_users"            # ban/unban, roles, sessions
    MODERATE_CONTENT = "moderate_content"    # hide/delete any book or group
    VIEW_AUDIT = "view_audit"                # audit log and security view
    EXPORT_DATA = "export_data"              # CSV exports
    MANAGE_ALL_BOOKS = "manage_all_books"    # view/edit/delete every book


class GroupPermission(str, Enum):
    """Per-member permissions inside a group (columns on group_members)."""

    CREATE = "can_create"                    # add books to the group
    UPDATE = "can_update"                    # edit the group's books
    ASSIGN = "can_assign"                    # assign group books to members


ROLE_PERMISSIONS: dict[str, frozenset] = {
    Role.USER.value: frozenset(),
    Role.ADMIN.value: frozenset(Permission),
}


def is_admin(user) -> bool:
    return getattr(user, "role", None) == Role.ADMIN.value


def has_permission(user, permission: Permission) -> bool:
    return permission in ROLE_PERMISSIONS.get(getattr(user, "role", None), frozenset())


def require_permission(permission: Permission):
    """FastAPI dependency: 401 without a valid session, 403 without the permission."""
    from core.deps import get_current_user      # late import: core.deps imports this module

    def _check(user=Depends(get_current_user)):
        if not has_permission(user, permission):
            raise HTTPException(status.HTTP_403_FORBIDDEN, "Admin privileges required")
        return user

    return _check
