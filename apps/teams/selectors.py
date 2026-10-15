"""Read queries for teams, memberships, and invitations."""

from django.db.models import Prefetch, QuerySet

from apps.accounts.models import CustomUser
from apps.accounts.roles import (
    ROLE_ADMIN,
    ROLE_COORDINATOR,
    ROLE_HOD,
    ROLE_STUDENT,
    ROLE_SUPERVISOR,
)
from apps.common.permissions import user_has_any_role
from apps.teams.models import Team, TeamInvitation, TeamMember


def get_visible_teams_for_user(user: CustomUser) -> QuerySet[Team]:
    """Returns institution-scoped teams visible to the current user."""
    if not user.is_authenticated or not user.institution_id:
        return Team.objects.none()

    active_members = Prefetch(
        "memberships",
        queryset=TeamMember.objects.filter(is_active=True).select_related("student"),
    )
    qs = (
        Team.objects.for_institution(user.institution_id)
        .exclude(status=Team.Status.DISBANDED)
        .select_related("leader")
        .prefetch_related(active_members)
    )
    if user_has_any_role(user, (ROLE_COORDINATOR, ROLE_ADMIN, ROLE_HOD, ROLE_SUPERVISOR)):
        return qs
    return qs.filter(memberships__student=user, memberships__is_active=True).distinct()


def get_active_team_for_student(user: CustomUser, academic_year: str = "") -> Team | None:
    """Returns the student's current active team, optionally filtered by academic year."""
    if not user.is_authenticated or not user.institution_id:
        return None
    qs = (
        TeamMember.objects.for_institution(user.institution_id)
        .filter(student=user, is_active=True)
        .exclude(team__status=Team.Status.DISBANDED)
        .select_related("team", "team__leader")
    )
    if academic_year:
        qs = qs.filter(academic_year=academic_year)
    membership = qs.order_by("-academic_year", "-joined_at").first()
    return membership.team if membership else None


def get_pending_invitations_for_student(user: CustomUser) -> QuerySet[TeamInvitation]:
    """Returns pending invitations received by a student in their institution."""
    if not user.is_authenticated or not user.institution_id:
        return TeamInvitation.objects.none()
    return (
        TeamInvitation.objects.for_institution(user.institution_id)
        .filter(
            invitee=user,
            status=TeamInvitation.Status.PENDING,
            team__status=Team.Status.FORMING,
        )
        .select_related("team", "invited_by", "team__leader")
    )


def get_invitations_for_team(team: Team) -> QuerySet[TeamInvitation]:
    """Returns all invitations for a team."""
    return team.invitations.select_related("invitee", "invited_by").order_by("-created_at")


def get_invitable_students_for_team(team: Team) -> QuerySet[CustomUser]:
    """Lists active students in the institution not yet in an active team for that year."""
    busy_student_ids = TeamMember.objects.filter(
        institution_id=team.institution_id,
        academic_year=team.academic_year,
        is_active=True,
    ).values_list("student_id", flat=True)
    return (
        CustomUser.objects.filter(
            institution_id=team.institution_id,
            is_active=True,
            groups__name=ROLE_STUDENT,
        )
        .exclude(id__in=busy_student_ids)
        .distinct()
        .order_by("first_name", "username")
    )
