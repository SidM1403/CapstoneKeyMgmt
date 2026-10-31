"""Role and object-level permissions for Supervision Logs and Repository Links."""

from rest_framework.permissions import BasePermission

from apps.accounts.roles import (
    ROLE_ADMIN,
    ROLE_COORDINATOR,
    ROLE_HOD,
    ROLE_STUDENT,
    ROLE_SUPERVISOR,
)
from apps.allocations.services import is_user_allocated_supervisor, is_user_in_allocated_team
from apps.common.permissions import user_has_any_role

SUPERVISION_VIEW_ROLES = (ROLE_STUDENT, ROLE_SUPERVISOR, ROLE_COORDINATOR, ROLE_HOD, ROLE_ADMIN)


def can_access_supervision_allocation(user, allocation_id) -> bool:
    """Checks whether user belongs to the team, supervises it, or is Coordinator/Admin/HOD."""
    if not user or not user.is_authenticated or not user.institution_id:
        return False
    if user_has_any_role(user, (ROLE_COORDINATOR, ROLE_ADMIN, ROLE_HOD)):
        return True
    return is_user_allocated_supervisor(
        allocation_id=allocation_id, user=user
    ) or is_user_in_allocated_team(allocation_id=allocation_id, user=user)


class CanAccessSupervisionResource(BasePermission):
    """DRF permission restricting supervision meeting logs & repo links to project members."""

    def has_permission(self, request, view) -> bool:
        return user_has_any_role(request.user, SUPERVISION_VIEW_ROLES)

    def has_object_permission(self, request, view, obj) -> bool:
        if request.user.institution_id != obj.institution_id:
            return False
        return can_access_supervision_allocation(request.user, obj.allocation_id)
