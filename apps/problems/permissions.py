"""Role and object-level permissions for the Problem Statement Marketplace."""

from rest_framework.permissions import BasePermission

from apps.accounts.roles import (
    ROLE_ADMIN,
    ROLE_COORDINATOR,
    ROLE_HOD,
    ROLE_SPONSOR,
    ROLE_STUDENT,
    ROLE_SUPERVISOR,
)
from apps.common.permissions import user_has_any_role
from apps.problems.models import ProblemStatement

MARKETPLACE_VIEW_ROLES = (
    ROLE_STUDENT,
    ROLE_SUPERVISOR,
    ROLE_COORDINATOR,
    ROLE_HOD,
    ROLE_SPONSOR,
    ROLE_ADMIN,
)
PROBLEM_SUBMITTER_ROLES = (
    ROLE_SUPERVISOR,
    ROLE_COORDINATOR,
    ROLE_HOD,
    ROLE_SPONSOR,
    ROLE_ADMIN,
)
PROBLEM_CURATOR_ROLES = (ROLE_COORDINATOR, ROLE_ADMIN)


class CanUseMarketplace(BasePermission):
    """Enforces marketplace read/write roles and object ownership."""

    def has_permission(self, request, view) -> bool:
        if request.method in ("GET", "HEAD", "OPTIONS"):
            return user_has_any_role(request.user, MARKETPLACE_VIEW_ROLES)
        return user_has_any_role(request.user, PROBLEM_SUBMITTER_ROLES)

    def has_object_permission(self, request, view, obj: ProblemStatement) -> bool:
        if request.user.institution_id != obj.institution_id:
            return False
        if user_has_any_role(request.user, PROBLEM_CURATOR_ROLES):
            return True
        if request.method in ("GET", "HEAD", "OPTIONS"):
            if obj.status in (ProblemStatement.Status.PUBLISHED, ProblemStatement.Status.ALLOCATED):
                return user_has_any_role(request.user, MARKETPLACE_VIEW_ROLES)
            return obj.submitted_by_id == request.user.id
        return obj.submitted_by_id == request.user.id


class CanCurateProblem(BasePermission):
    """Restricts curation actions (approve/reject/publish) to Coordinators & Admins."""

    def has_permission(self, request, view) -> bool:
        return user_has_any_role(request.user, PROBLEM_CURATOR_ROLES)
