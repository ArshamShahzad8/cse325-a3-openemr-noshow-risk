"""Minimal role-based access control for review and admin functions.

Simulates OpenEMR ACL checks (acl_check) with three roles. Deny by default: an unknown or
empty role has no permissions.
"""

from __future__ import annotations

from dataclasses import dataclass

RECEPTIONIST = "receptionist"
CLINICIAN = "clinician"
ADMIN = "admin"

PERMISSIONS: dict[str, frozenset[str]] = {
    RECEPTIONIST: frozenset(),
    CLINICIAN: frozenset({"review.decide"}),
    ADMIN: frozenset({"review.decide", "policy.update", "incident.review"}),
}


class AccessDeniedError(PermissionError):
    pass


@dataclass(frozen=True)
class User:
    user_id: str
    role: str


def require(user: User, permission: str) -> None:
    if permission not in PERMISSIONS.get(user.role, frozenset()):
        raise AccessDeniedError(f"role {user.role!r} lacks {permission!r}")
