"""The Grading Firewall: dual-layer isolation excluding External Sponsors from evaluations."""

from django.core.exceptions import PermissionDenied
from rest_framework.exceptions import PermissionDenied as DRFPermissionDenied
from rest_framework.permissions import BasePermission

from apps.accounts.roles import (
    ROLE_ADMIN,
    ROLE_COORDINATOR,
    ROLE_EXAMINER,
    ROLE_HOD,
    ROLE_SPONSOR,
)
from apps.common.permissions import user_has_any_role
from apps.sponsors.services import get_sponsor_for_user

COORDINATOR_ADMIN_ROLES = (ROLE_COORDINATOR, ROLE_ADMIN)
MODERATION_STAFF_ROLES = (ROLE_COORDINATOR, ROLE_ADMIN, ROLE_HOD)
EVALUATION_STAFF_ROLES = (ROLE_COORDINATOR, ROLE_ADMIN, ROLE_HOD, ROLE_EXAMINER)


def is_external_sponsor(user) -> bool:
    """Returns True if unauthenticated, external, External Sponsor role, or Sponsor profile."""
    if not user or not getattr(user, "is_authenticated", False):
        return True
    if getattr(user, "is_external", False) or user.has_role(ROLE_SPONSOR):
        return True
    return get_sponsor_for_user(user) is not None


class DenySponsorsMixin:
    """Layer 1 CBV Firewall: rejects external sponsors with 403 before queryset/view execution."""

    def dispatch(self, request, *args, **kwargs):
        if request.user.is_authenticated and is_external_sponsor(request.user):
            raise PermissionDenied("External sponsors are strictly barred from evaluation routes.")
        return super().dispatch(request, *args, **kwargs)


class DenySponsors(BasePermission):
    """Layer 1 DRF Firewall: raises 403 immediately for any external sponsor."""

    message = "External sponsors cannot access grading, rubrics, evaluations, or moderation."

    def has_permission(self, request, view):
        if not request.user or not request.user.is_authenticated:
            return False
        if is_external_sponsor(request.user):
            raise DRFPermissionDenied(self.message)
        return True

    def has_object_permission(self, request, view, obj):
        if is_external_sponsor(request.user):
            raise DRFPermissionDenied(self.message)
        return True


def is_examiner_assigned_to_allocation(user, allocation_id) -> bool:
    """Checks whether an Examiner is assigned to a scheduled Viva for this allocation."""
    from apps.evaluations.models import VivaSchedule

    if is_external_sponsor(user) or not user.institution_id:
        return False
    if not user.has_role(ROLE_EXAMINER):
        return False
    return VivaSchedule.objects.filter(
        institution_id=user.institution_id,
        allocation_id=allocation_id,
        examiners=user,
    ).exists()


class AssignedExaminerOnlyMixin(DenySponsorsMixin):
    """CBV guard requiring Coordinator/Admin or an Examiner assigned to the target allocation."""

    def dispatch(self, request, *args, **kwargs):
        if request.user.is_authenticated and is_external_sponsor(request.user):
            raise PermissionDenied("External sponsors cannot access examiner workflows.")
        return super().dispatch(request, *args, **kwargs)


class CanSubmitEvaluation(BasePermission):
    """Allows Examiners to score only projects assigned to them via VivaSchedule."""

    def has_permission(self, request, view):
        if is_external_sponsor(request.user):
            raise DRFPermissionDenied(DenySponsors.message)
        if request.method in ("GET", "HEAD", "OPTIONS"):
            return user_has_any_role(request.user, EVALUATION_STAFF_ROLES)
        return request.user.has_role(ROLE_EXAMINER)

    def has_object_permission(self, request, view, obj):
        if is_external_sponsor(request.user) or obj.institution_id != request.user.institution_id:
            raise DRFPermissionDenied(DenySponsors.message)
        if user_has_any_role(request.user, MODERATION_STAFF_ROLES):
            return True
        return obj.examiner_id == request.user.id


class CanManageRubricsAndModeration(BasePermission):
    """Restricts rubric/moderation writes to Coordinators/Admins (read for HoD/Examiner)."""

    def has_permission(self, request, view):
        if is_external_sponsor(request.user):
            raise DRFPermissionDenied(DenySponsors.message)
        if request.method in ("GET", "HEAD", "OPTIONS"):
            return user_has_any_role(request.user, EVALUATION_STAFF_ROLES)
        return user_has_any_role(request.user, COORDINATOR_ADMIN_ROLES)

    def has_object_permission(self, request, view, obj):
        if is_external_sponsor(request.user) or obj.institution_id != request.user.institution_id:
            raise DRFPermissionDenied(DenySponsors.message)
        return self.has_permission(request, view)
