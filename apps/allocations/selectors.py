"""Read queries for team preferences and project allocations."""

from django.db.models import QuerySet

from apps.accounts.models import CustomUser
from apps.accounts.roles import ROLE_ADMIN, ROLE_COORDINATOR, ROLE_HOD, ROLE_SUPERVISOR
from apps.allocations.models import ProjectAllocation, TeamPreference
from apps.common.permissions import user_has_any_role
from apps.teams.models import Team


def get_preferences_for_team(team_id, institution_id) -> QuerySet[TeamPreference]:
    """Returns ordered preferences for a team within an institution."""
    return (
        TeamPreference.objects.for_institution(institution_id)
        .filter(team_id=team_id)
        .select_related("problem_statement")
        .order_by("rank")
    )


def get_allocations_for_user(
    user: CustomUser, academic_year: str = ""
) -> QuerySet[ProjectAllocation]:
    """Returns institution-scoped allocations visible to the current user."""
    if not user.is_authenticated or not user.institution_id:
        return ProjectAllocation.objects.none()

    qs = (
        ProjectAllocation.objects.for_institution(user.institution_id)
        .filter(status=ProjectAllocation.Status.ACTIVE)
        .select_related("team", "team__leader", "problem_statement", "supervisor")
    )
    if academic_year:
        qs = qs.filter(academic_year=academic_year)

    if user_has_any_role(user, (ROLE_COORDINATOR, ROLE_ADMIN, ROLE_HOD)):
        return qs
    if user_has_any_role(user, (ROLE_SUPERVISOR,)):
        return qs.filter(supervisor=user)
    return qs.filter(team__memberships__student=user, team__memberships__is_active=True).distinct()


def get_allocation_for_team(team: Team) -> ProjectAllocation | None:
    """Returns active allocation for a team if one exists."""
    return (
        ProjectAllocation.objects.for_institution(team.institution_id)
        .filter(team=team, status=ProjectAllocation.Status.ACTIVE)
        .select_related("problem_statement", "supervisor")
        .first()
    )
