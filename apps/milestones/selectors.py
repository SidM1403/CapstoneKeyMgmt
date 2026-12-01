"""Read queries for Milestones, Templates, Deliverables, and Versions."""

from django.db.models import Prefetch, QuerySet

from apps.accounts.models import CustomUser
from apps.accounts.roles import (
    ROLE_ADMIN,
    ROLE_COORDINATOR,
    ROLE_EXAMINER,
    ROLE_HOD,
    ROLE_SPONSOR,
    ROLE_SUPERVISOR,
)
from apps.common.permissions import user_has_any_role
from apps.milestones.models import Deliverable, DeliverableVersion, Milestone, MilestoneTemplate
from apps.milestones.permissions import MILESTONE_MANAGER_ROLES
from apps.sponsors.services import get_sponsor_for_user


def get_visible_milestones_for_user(
    user: CustomUser,
    *,
    allocation_id=None,
    status_filter: str = "",
) -> QuerySet[Milestone]:
    """Returns institution-scoped milestones filtered by user role and optional filters."""
    if not user.is_authenticated or not user.institution_id:
        return Milestone.objects.none()

    deliverable_prefetch = Prefetch(
        "deliverables",
        queryset=Deliverable.objects.prefetch_related(
            Prefetch(
                "versions",
                queryset=DeliverableVersion.objects.select_related("submitted_by").order_by(
                    "-version_number"
                ),
            )
        ),
    )
    qs = (
        Milestone.objects.for_institution(user.institution_id)
        .select_related(
            "allocation",
            "allocation__team",
            "allocation__problem_statement",
            "allocation__supervisor",
        )
        .prefetch_related(deliverable_prefetch)
    )
    if allocation_id:
        qs = qs.filter(allocation_id=allocation_id)
    if status_filter:
        qs = qs.filter(status=status_filter)

    if user_has_any_role(user, (ROLE_COORDINATOR, ROLE_ADMIN, ROLE_HOD, ROLE_EXAMINER)):
        return qs
    if user_has_any_role(user, (ROLE_SUPERVISOR,)):
        return qs.filter(allocation__supervisor=user)
    if user_has_any_role(user, (ROLE_SPONSOR,)):
        sponsor = get_sponsor_for_user(user)
        if sponsor is None or not sponsor.is_verified:
            return Milestone.objects.none()
        return qs.filter(allocation__problem_statement__sponsor_id=sponsor.id)

    return qs.filter(
        allocation__team__memberships__student=user,
        allocation__team__memberships__is_active=True,
    ).distinct()


def get_visible_deliverables_for_user(user: CustomUser) -> QuerySet[Deliverable]:
    """Returns deliverables visible to the current user based on milestone scope."""
    visible_milestone_ids = get_visible_milestones_for_user(user).values_list("id", flat=True)
    return (
        Deliverable.objects.for_institution(user.institution_id)
        .filter(milestone_id__in=visible_milestone_ids)
        .select_related("milestone", "milestone__allocation")
        .prefetch_related("versions__submitted_by")
    )


def get_active_templates_for_institution(institution_id) -> QuerySet[MilestoneTemplate]:
    """Returns active milestone templates belonging to the institution."""
    return MilestoneTemplate.objects.for_institution(institution_id).filter(is_active=True)


def can_manage_milestones(user: CustomUser) -> bool:
    return user_has_any_role(user, MILESTONE_MANAGER_ROLES)
