"""Role and object-level permissions for Team Formation."""

from rest_framework.permissions import BasePermission

from apps.accounts.roles import (
    ROLE_ADMIN,
    ROLE_COORDINATOR,
    ROLE_HOD,
    ROLE_STUDENT,
    ROLE_SUPERVISOR,
)
from apps.common.permissions import user_has_any_role
from apps.teams.models import Team

TEAM_VIEW_ROLES = (ROLE_STUDENT, ROLE_SUPERVISOR, ROLE_COORDINATOR, ROLE_HOD, ROLE_ADMIN)
TEAM_COORDINATOR_ROLES = (ROLE_COORDINATOR, ROLE_ADMIN)
TEAM_CREATOR_ROLES = (ROLE_STUDENT, ROLE_COORDINATOR, ROLE_ADMIN)


class CanManageTeam(BasePermission):
    """Allows institution members to view and team leaders/coordinators to mutate."""

    def has_permission(self, request, view) -> bool:
        if request.method in ("GET", "HEAD", "OPTIONS"):
            return user_has_any_role(request.user, TEAM_VIEW_ROLES)
        return user_has_any_role(request.user, TEAM_CREATOR_ROLES)

    def has_object_permission(self, request, view, obj: Team) -> bool:
        if request.user.institution_id != obj.institution_id:
            return False
        if request.method in ("GET", "HEAD", "OPTIONS"):
            if user_has_any_role(
                request.user, (ROLE_COORDINATOR, ROLE_ADMIN, ROLE_HOD, ROLE_SUPERVISOR)
            ):
                return True
            return obj.memberships.filter(student_id=request.user.id, is_active=True).exists()
        if user_has_any_role(request.user, TEAM_COORDINATOR_ROLES):
            return True
        return obj.leader_id == request.user.id
