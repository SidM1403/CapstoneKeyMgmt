"""Layer 2 Grading Firewall Selectors & N+1-optimized evaluation queries."""

from django.db.models import Prefetch, QuerySet

from apps.accounts.roles import ROLE_EXAMINER, ROLE_SUPERVISOR
from apps.allocations.services import is_user_in_allocated_team
from apps.common.permissions import user_has_any_role
from apps.evaluations.models import Evaluation, Moderation, Rubric, VivaSchedule
from apps.evaluations.permissions import (
    EVALUATION_STAFF_ROLES,
    MODERATION_STAFF_ROLES,
    is_external_sponsor,
)


def get_visible_rubrics_for_user(user) -> QuerySet[Rubric]:
    if is_external_sponsor(user) or not user.institution_id:
        return Rubric.objects.none()
    if not user_has_any_role(user, EVALUATION_STAFF_ROLES):
        return Rubric.objects.none()
    return Rubric.objects.for_institution(user.institution_id).order_by("programme", "name")


def get_visible_vivas_for_user(user) -> QuerySet[VivaSchedule]:
    if is_external_sponsor(user) or not user.institution_id:
        return VivaSchedule.objects.none()

    qs = (
        VivaSchedule.objects.for_institution(user.institution_id)
        .select_related("allocation", "allocation__team", "allocation__problem_statement")
        .prefetch_related("examiners")
        .order_by("scheduled_at")
    )
    if user_has_any_role(user, MODERATION_STAFF_ROLES):
        return qs
    if user.has_role(ROLE_EXAMINER):
        return qs.filter(examiners=user)
    if user.has_role(ROLE_SUPERVISOR):
        return qs.filter(allocation__supervisor=user)
    # Students see only their own team's viva schedules
    candidate_ids = [
        v.id for v in qs if is_user_in_allocated_team(allocation_id=v.allocation_id, user=user)
    ]
    return qs.filter(id__in=candidate_ids)


def get_visible_evaluations_for_user(user) -> QuerySet[Evaluation]:
    """Layer 2 Firewall: returns .none() for sponsors/students; examiners see only their own."""
    if is_external_sponsor(user) or not user.institution_id:
        return Evaluation.objects.none()
    qs = (
        Evaluation.objects.for_institution(user.institution_id)
        .select_related(
            "allocation",
            "allocation__team",
            "allocation__problem_statement",
            "examiner",
            "rubric",
        )
        .order_by("-evaluated_at")
    )
    if user_has_any_role(user, MODERATION_STAFF_ROLES):
        return qs
    if user.has_role(ROLE_EXAMINER):
        return qs.filter(examiner=user)
    return Evaluation.objects.none()


def get_visible_moderations_for_user(user, *, status_filter: str = "") -> QuerySet[Moderation]:
    """Layer 2 Firewall: Moderation queue strictly visible to Coordinator/Admin/HoD."""
    if is_external_sponsor(user) or not user.institution_id:
        return Moderation.objects.none()
    if not user_has_any_role(user, MODERATION_STAFF_ROLES):
        return Moderation.objects.none()

    qs = (
        Moderation.objects.for_institution(user.institution_id)
        .select_related(
            "allocation",
            "allocation__team",
            "allocation__problem_statement",
            "rubric",
            "moderator",
        )
        .prefetch_related(
            Prefetch(
                "allocation__evaluations",
                queryset=Evaluation.objects.select_related("examiner").filter(is_final=True),
            )
        )
        .order_by("-created_at")
    )
    if status_filter:
        qs = qs.filter(status=status_filter)
    return qs


def get_examiner_scoring_queue(user) -> QuerySet[VivaSchedule]:
    """High-speed scoring queue prefetched to load 20+ assigned vivas with constant query count."""
    if is_external_sponsor(user) or not user.institution_id:
        return VivaSchedule.objects.none()
    if not user_has_any_role(user, EVALUATION_STAFF_ROLES):
        return VivaSchedule.objects.none()

    qs = (
        VivaSchedule.objects.for_institution(user.institution_id)
        .select_related(
            "allocation",
            "allocation__team",
            "allocation__problem_statement",
            "allocation__supervisor",
        )
        .prefetch_related(
            "examiners",
            Prefetch(
                "allocation__evaluations",
                queryset=Evaluation.objects.select_related("rubric").filter(examiner=user),
                to_attr="my_evaluations",
            ),
        )
        .order_by("scheduled_at")
    )
    if user_has_any_role(user, MODERATION_STAFF_ROLES):
        return qs
    return qs.filter(examiners=user).distinct()
