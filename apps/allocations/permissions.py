"""Role and object-level permissions for Project Allocations."""

from rest_framework.permissions import BasePermission

from apps.accounts.roles import (
    ROLE_ADMIN,
    ROLE_COORDINATOR,
    ROLE_HOD,
    ROLE_STUDENT,
    ROLE_SUPERVISOR,
)
from apps.common.permissions import user_has_any_role
from apps.teams.services import is_user_team_member

ALLOCATION_VIEW_ROLES = (ROLE_STUDENT, ROLE_SUPERVISOR, ROLE_COORDINATOR, ROLE_HOD, ROLE_ADMIN)
ALLOCATION_ADMIN_ROLES = (ROLE_COORDINATOR, ROLE_ADMIN)


class CanViewOrManageAllocation(BasePermission):
    """Restricts allocation list/detail by institution and role/membership."""

    def has_permission(self, request, view) -> bool:
        return user_has_any_role(request.user, ALLOCATION_VIEW_ROLES)

    def has_object_permission(self, request, view, obj) -> bool:
        if request.user.institution_id != obj.institution_id:
            return False
        if user_has_any_role(request.user, (ROLE_COORDINATOR, ROLE_ADMIN, ROLE_HOD)):
            return True
        if obj.supervisor_id == request.user.id:
            return True
        return is_user_team_member(team_id=obj.team_id, user=request.user)


class CanRunAllocation(BasePermission):
    """Only Coordinators and Admins can run or manually override allocations."""

    def has_permission(self, request, view) -> bool:
        return user_has_any_role(request.user, ALLOCATION_ADMIN_ROLES)
