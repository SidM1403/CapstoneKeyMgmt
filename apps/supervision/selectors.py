"""Read queries for Supervision Meeting Logs and Project Repository Links."""

from django.db.models import QuerySet

from apps.accounts.models import CustomUser
from apps.accounts.roles import ROLE_ADMIN, ROLE_COORDINATOR, ROLE_HOD, ROLE_SUPERVISOR
from apps.common.permissions import user_has_any_role
from apps.supervision.models import MeetingLog, ProjectRepositoryLink


def get_visible_meetings_for_user(user: CustomUser, *, allocation_id=None) -> QuerySet[MeetingLog]:
    """Returns institution-scoped meeting logs visible to the user."""
    if not user.is_authenticated or not user.institution_id:
        return MeetingLog.objects.none()

    qs = (
        MeetingLog.objects.for_institution(user.institution_id)
        .select_related("allocation", "allocation__team", "allocation__problem_statement")
        .prefetch_related("attendees")
    )
    if allocation_id:
        qs = qs.filter(allocation_id=allocation_id)

    if user_has_any_role(user, (ROLE_COORDINATOR, ROLE_ADMIN, ROLE_HOD)):
        return qs
    if user_has_any_role(user, (ROLE_SUPERVISOR,)):
        return qs.filter(allocation__supervisor=user)
    return qs.filter(
        allocation__team__memberships__student=user,
        allocation__team__memberships__is_active=True,
    ).distinct()


def get_visible_repo_links_for_user(user: CustomUser) -> QuerySet[ProjectRepositoryLink]:
    """Returns institution-scoped repository links visible to the user."""
    if not user.is_authenticated or not user.institution_id:
        return ProjectRepositoryLink.objects.none()

    qs = (
        ProjectRepositoryLink.objects.for_institution(user.institution_id)
        .select_related("allocation", "allocation__team")
        .order_by("-created_at")
    )
    if user_has_any_role(user, (ROLE_COORDINATOR, ROLE_ADMIN, ROLE_HOD)):
        return qs
    if user_has_any_role(user, (ROLE_SUPERVISOR,)):
        return qs.filter(allocation__supervisor=user)
    return qs.filter(
        allocation__team__memberships__student=user,
        allocation__team__memberships__is_active=True,
    ).distinct()
