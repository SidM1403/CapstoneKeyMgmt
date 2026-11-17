"""Permissions for Institutional Archive & Coordinator Showcase Governance."""

from rest_framework.permissions import BasePermission

from apps.accounts.roles import ROLE_ADMIN, ROLE_COORDINATOR, ROLE_HOD, ROLE_SPONSOR
from apps.allocations.services import is_user_allocated_supervisor, is_user_in_allocated_team
from apps.common.permissions import user_has_any_role
from apps.sponsors.services import get_sponsor_for_user

ARCHIVE_GOVERNANCE_ROLES = (ROLE_COORDINATOR, ROLE_ADMIN)
ARCHIVE_STAFF_READ_ROLES = (ROLE_COORDINATOR, ROLE_ADMIN, ROLE_HOD)


def is_external_sponsor(user) -> bool:
    if not user or not getattr(user, "is_authenticated", False):
        return False
    return bool(
        getattr(user, "is_external", False)
        or user.has_role(ROLE_SPONSOR)
        or get_sponsor_for_user(user) is not None
    )


def can_archive_allocation(user, allocation_id) -> bool:
    if not user or not getattr(user, "is_authenticated", False) or not user.institution_id:
        return False
    if is_external_sponsor(user):
        return False
    if user_has_any_role(user, ARCHIVE_GOVERNANCE_ROLES):
        return True
    return is_user_allocated_supervisor(allocation_id=allocation_id, user=user) or (
        is_user_in_allocated_team(allocation_id=allocation_id, user=user)
    )


class CanManageShowcasePermission(BasePermission):
    """Only Project Coordinators & Administrators can approve/revoke showcase publication."""

    def has_permission(self, request, view):
        if getattr(view, "action", None) == "set_permission":
            return user_has_any_role(request.user, ARCHIVE_GOVERNANCE_ROLES) and (
                not is_external_sponsor(request.user)
            )
        return request.user and request.user.is_authenticated and bool(request.user.institution_id)
