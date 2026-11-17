"""Access controls for Dashboards & Exports respecting the Grading Firewall."""

from django.core.exceptions import PermissionDenied
from rest_framework.exceptions import PermissionDenied as DRFPermissionDenied
from rest_framework.permissions import BasePermission

from apps.accounts.roles import (
    ROLE_ADMIN,
    ROLE_COORDINATOR,
    ROLE_EXAMINER,
    ROLE_HOD,
    ROLE_SPONSOR,
    ROLE_SUPERVISOR,
)
from apps.common.permissions import user_has_any_role
from apps.sponsors.services import get_sponsor_for_user

VARIANCE_ALLOWED_ROLES = (ROLE_COORDINATOR, ROLE_HOD, ROLE_ADMIN)
DEPARTMENT_STAFF_ROLES = (ROLE_COORDINATOR, ROLE_HOD, ROLE_ADMIN, ROLE_SUPERVISOR, ROLE_EXAMINER)
SUPERVISOR_DASHBOARD_ROLES = (ROLE_COORDINATOR, ROLE_HOD, ROLE_ADMIN, ROLE_SUPERVISOR)
SPONSOR_DASHBOARD_ROLES = (ROLE_COORDINATOR, ROLE_HOD, ROLE_ADMIN, ROLE_SPONSOR)


def is_external_sponsor(user) -> bool:
    if not user or not getattr(user, "is_authenticated", False):
        return True
    return bool(
        getattr(user, "is_external", False)
        or user.has_role(ROLE_SPONSOR)
        or get_sponsor_for_user(user) is not None
    )


class DenySponsorsMixin:
    """CBV Firewall rejecting external sponsors immediately with HTTP 403."""

    def dispatch(self, request, *args, **kwargs):
        if request.user.is_authenticated and is_external_sponsor(request.user):
            raise PermissionDenied("External sponsors cannot access this institutional report.")
        return super().dispatch(request, *args, **kwargs)


class ExaminerVarianceAccessMixin(DenySponsorsMixin):
    """Strictly restricts Examiner Variance analytics to Coordinator, HoD, and Admin."""

    def dispatch(self, request, *args, **kwargs):
        if not request.user.is_authenticated:
            return super().dispatch(request, *args, **kwargs)
        if is_external_sponsor(request.user) or not user_has_any_role(
            request.user, VARIANCE_ALLOWED_ROLES
        ):
            raise PermissionDenied(
                "Examiner variance analytics are restricted to Coordinators, HoDs, and Admins."
            )
        return super().dispatch(request, *args, **kwargs)


class CanViewDepartmentDashboard(BasePermission):
    def has_permission(self, request, view):
        if is_external_sponsor(request.user):
            raise DRFPermissionDenied("External sponsors cannot access staff metrics.")
        return user_has_any_role(request.user, DEPARTMENT_STAFF_ROLES)


class CanViewExaminerVariance(BasePermission):
    def has_permission(self, request, view):
        if is_external_sponsor(request.user):
            raise DRFPermissionDenied("External sponsors cannot access examiner variance.")
        if not user_has_any_role(request.user, VARIANCE_ALLOWED_ROLES):
            raise DRFPermissionDenied(
                "Only Coordinators, HoDs, and Administrators may view examiner variance."
            )
        return True


class CanViewSponsorDashboard(BasePermission):
    def has_permission(self, request, view):
        if not request.user or not request.user.is_authenticated:
            return False
        return user_has_any_role(request.user, SPONSOR_DASHBOARD_ROLES)
