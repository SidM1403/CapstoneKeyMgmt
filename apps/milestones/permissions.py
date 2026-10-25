"""Role and object-level permissions for Milestones and Deliverables."""

import uuid

from rest_framework.permissions import BasePermission

from apps.accounts.roles import (
    ROLE_ADMIN,
    ROLE_COORDINATOR,
    ROLE_EXAMINER,
    ROLE_HOD,
    ROLE_SPONSOR,
    ROLE_STUDENT,
    ROLE_SUPERVISOR,
)
from apps.allocations.services import (
    get_allocation_dto,
    is_user_allocated_supervisor,
    is_user_allocation_sponsor,
    is_user_in_allocated_team,
)
from apps.common.permissions import user_has_any_role

MILESTONE_VIEW_ROLES = (
    ROLE_STUDENT,
    ROLE_SUPERVISOR,
    ROLE_COORDINATOR,
    ROLE_EXAMINER,
    ROLE_HOD,
    ROLE_SPONSOR,
    ROLE_ADMIN,
)
MILESTONE_MANAGER_ROLES = (ROLE_SUPERVISOR, ROLE_COORDINATOR, ROLE_ADMIN)
OVERSIGHT_VIEW_ROLES = (ROLE_COORDINATOR, ROLE_ADMIN, ROLE_HOD, ROLE_EXAMINER)


def can_user_view_allocation_artifacts(user, allocation_id: uuid.UUID) -> bool:
    """Checks whether user is allowed to view milestones/deliverables for an allocation."""
    if not user or not user.is_authenticated or not user.institution_id:
        return False
    dto = get_allocation_dto(allocation_id=allocation_id, institution_id=user.institution_id)
    if dto is None:
        return False
    if user_has_any_role(user, OVERSIGHT_VIEW_ROLES):
        return True
    if is_user_allocated_supervisor(allocation_id=allocation_id, user=user):
        return True
    if is_user_in_allocated_team(allocation_id=allocation_id, user=user):
        return True
    if user_has_any_role(user, (ROLE_SPONSOR,)):
        return is_user_allocation_sponsor(allocation_id=allocation_id, user=user)
    return False


def can_user_submit_deliverable(user, allocation_id: uuid.UUID) -> bool:
    """Only active members of the allocated team may submit deliverable versions."""
    if not user or not user.is_authenticated or not user.institution_id:
        return False
    if not user_has_any_role(user, (ROLE_STUDENT,)):
        return False
    return is_user_in_allocated_team(allocation_id=allocation_id, user=user)


def can_user_approve_milestone(user, allocation_id: uuid.UUID) -> bool:
    """Only the assigned supervisor or a coordinator/admin may approve milestones."""
    if not user or not user.is_authenticated or not user.institution_id:
        return False
    dto = get_allocation_dto(allocation_id=allocation_id, institution_id=user.institution_id)
    if dto is None:
        return False
    if user_has_any_role(user, (ROLE_COORDINATOR, ROLE_ADMIN)):
        return True
    return is_user_allocated_supervisor(allocation_id=allocation_id, user=user)


class CanAccessMilestone(BasePermission):
    """DRF permission governing Milestone retrieval and approval."""

    def has_permission(self, request, view) -> bool:
        return user_has_any_role(request.user, MILESTONE_VIEW_ROLES)

    def has_object_permission(self, request, view, obj) -> bool:
        if request.user.institution_id != obj.institution_id:
            return False
        if request.method in ("GET", "HEAD", "OPTIONS"):
            return can_user_view_allocation_artifacts(request.user, obj.allocation_id)
        return can_user_approve_milestone(request.user, obj.allocation_id)


class CanAccessDeliverable(BasePermission):
    """DRF permission governing Deliverable reads and submission uploads."""

    def has_permission(self, request, view) -> bool:
        return user_has_any_role(request.user, MILESTONE_VIEW_ROLES)

    def has_object_permission(self, request, view, obj) -> bool:
        if request.user.institution_id != obj.institution_id:
            return False
        if request.method in ("GET", "HEAD", "OPTIONS"):
            return can_user_view_allocation_artifacts(request.user, obj.milestone.allocation_id)
        return can_user_submit_deliverable(request.user, obj.milestone.allocation_id)
