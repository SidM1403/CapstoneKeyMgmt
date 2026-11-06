"""Access controls for Similarity Review Queue (strictly excludes External Sponsors)."""

from rest_framework.permissions import BasePermission

from apps.accounts.roles import (
    ROLE_ADMIN,
    ROLE_COORDINATOR,
    ROLE_EXAMINER,
    ROLE_HOD,
    ROLE_SPONSOR,
    ROLE_SUPERVISOR,
)
from apps.allocations.services import is_user_allocated_supervisor
from apps.common.permissions import user_has_any_role
from apps.milestones.services import get_deliverable_version_dto

SIMILARITY_STAFF_ROLES = (
    ROLE_COORDINATOR,
    ROLE_ADMIN,
    ROLE_SUPERVISOR,
    ROLE_HOD,
    ROLE_EXAMINER,
)
SIMILARITY_REVIEWER_ROLES = (ROLE_COORDINATOR, ROLE_ADMIN, ROLE_SUPERVISOR)


def is_external_sponsor(user) -> bool:
    return bool(
        not user
        or not getattr(user, "is_authenticated", False)
        or getattr(user, "is_external", False)
        or user.has_role(ROLE_SPONSOR)
    )


def can_view_similarity_report(user, report) -> bool:
    if is_external_sponsor(user) or not user.institution_id:
        return False
    if report.institution_id != user.institution_id:
        return False
    if user_has_any_role(user, (ROLE_COORDINATOR, ROLE_ADMIN, ROLE_HOD, ROLE_EXAMINER)):
        return True
    if user_has_any_role(user, (ROLE_SUPERVISOR,)):
        dto = get_deliverable_version_dto(
            version_id=report.deliverable_version_id,
            institution_id=user.institution_id,
        )
        if dto is None:
            return False
        return is_user_allocated_supervisor(allocation_id=dto.allocation_id, user=user)
    return False


def can_review_similarity_report(user, report) -> bool:
    if is_external_sponsor(user) or not user.institution_id:
        return False
    if report.institution_id != user.institution_id:
        return False
    if user_has_any_role(user, (ROLE_COORDINATOR, ROLE_ADMIN)):
        return True
    if user_has_any_role(user, (ROLE_SUPERVISOR,)):
        dto = get_deliverable_version_dto(
            version_id=report.deliverable_version_id,
            institution_id=user.institution_id,
        )
        if dto is None:
            return False
        return is_user_allocated_supervisor(allocation_id=dto.allocation_id, user=user)
    return False


class CanAccessSimilarityQueue(BasePermission):
    """DRF permission denying Sponsors & Students from internal similarity reports."""

    def has_permission(self, request, view) -> bool:
        if is_external_sponsor(request.user):
            return False
        return user_has_any_role(request.user, SIMILARITY_STAFF_ROLES)

    def has_object_permission(self, request, view, obj) -> bool:
        if request.method in ("GET", "HEAD", "OPTIONS"):
            return can_view_similarity_report(request.user, obj)
        return can_review_similarity_report(request.user, obj)
