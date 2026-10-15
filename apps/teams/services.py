"""Business logic and exposed cross-app interfaces for Team Formation."""

import uuid
from dataclasses import dataclass

from django.core.exceptions import PermissionDenied, ValidationError
from django.db import IntegrityError, transaction
from django.utils import timezone

from apps.accounts.models import CustomUser
from apps.accounts.roles import ROLE_ADMIN, ROLE_COORDINATOR, ROLE_STUDENT
from apps.common.models import Institution
from apps.common.permissions import user_has_any_role
from apps.common.services import create_audit_log, send_notification
from apps.teams.models import Team, TeamInvitation, TeamMember


@dataclass(frozen=True)
class TeamProfileDTO:
    """Exposed read representation of a team and aggregated member attributes."""

    id: uuid.UUID
    name: str
    academic_year: str
    leader_id: uuid.UUID
    member_ids: tuple[uuid.UUID, ...]
    member_count: int
    departments: tuple[str, ...]
    skills: tuple[str, ...]
    is_cross_department: bool
    status: str


def _build_team_dto(team: Team) -> TeamProfileDTO:
    active_memberships = [
        m for m in team.memberships.select_related("student").all() if m.is_active
    ]
    departments = sorted(
        {m.student.department.strip() for m in active_memberships if m.student.department.strip()}
    )
    skill_set: set[str] = set()
    for m in active_memberships:
        for area in m.student.expertise_areas or []:
            cleaned = str(area).strip()
            if cleaned:
                skill_set.add(cleaned)
    member_ids = tuple(m.student_id for m in active_memberships)
    return TeamProfileDTO(
        id=team.id,
        name=team.name,
        academic_year=team.academic_year,
        leader_id=team.leader_id,
        member_ids=member_ids,
        member_count=len(member_ids),
        departments=tuple(departments),
        skills=tuple(sorted(skill_set)),
        is_cross_department=team.is_cross_department,
        status=team.status,
    )


def get_team_profile_dto(*, team_id: uuid.UUID, institution_id: uuid.UUID) -> TeamProfileDTO | None:
    """Exposed cross-app read helper returning team profile metadata."""
    team = (
        Team.objects.for_institution(institution_id)
        .filter(id=team_id)
        .prefetch_related("memberships__student")
        .first()
    )
    if team is None:
        return None
    return _build_team_dto(team)


def get_teams_for_allocation(
    *,
    institution_id: uuid.UUID,
    academic_year: str,
    lock_rows: bool = False,
) -> list[TeamProfileDTO]:
    """Returns forming teams with active members for allocation, optionally locked."""
    qs = Team.objects.for_institution(institution_id).filter(
        academic_year=academic_year,
        status=Team.Status.FORMING,
    )
    qs = qs.order_by("id").select_for_update() if lock_rows else qs.order_by("name", "id")
    teams = qs.prefetch_related("memberships__student")
    dtos = [_build_team_dto(t) for t in teams]
    return [dto for dto in dtos if dto.member_count > 0]


def is_user_team_member(*, team_id: uuid.UUID, user: CustomUser) -> bool:
    """Checks whether a user is an active member of the specified team."""
    if not user.is_authenticated or not user.institution_id:
        return False
    return TeamMember.objects.filter(
        team_id=team_id,
        institution_id=user.institution_id,
        student_id=user.id,
        is_active=True,
    ).exists()


def is_user_team_leader(*, team_id: uuid.UUID, user: CustomUser) -> bool:
    """Checks whether a user is the leader of the specified team."""
    if not user.is_authenticated or not user.institution_id:
        return False
    return Team.objects.filter(
        id=team_id,
        institution_id=user.institution_id,
        leader_id=user.id,
    ).exists()


def get_team_member_ids(*, team_id: uuid.UUID, institution_id: uuid.UUID) -> list[uuid.UUID]:
    """Returns active student UUIDs belonging to a team."""
    return list(
        TeamMember.objects.filter(
            team_id=team_id,
            institution_id=institution_id,
            is_active=True,
        ).values_list("student_id", flat=True)
    )


def recompute_cross_department(team: Team) -> bool:
    """Updates and returns team.is_cross_department based on active members' departments."""
    departments = {
        dept.strip().lower()
        for dept in TeamMember.objects.filter(team=team, is_active=True).values_list(
            "student__department", flat=True
        )
        if dept and dept.strip()
    }
    is_cross = len(departments) > 1
    if team.is_cross_department != is_cross:
        team.is_cross_department = is_cross
        team.save(update_fields=["is_cross_department", "updated_at"])
    return is_cross


@transaction.atomic
def create_team(
    *,
    institution: Institution,
    leader: CustomUser,
    name: str,
    academic_year: str,
    ip_address: str | None = None,
) -> Team:
    """Creates a forming team and binds the creating student as its leader."""
    if leader.institution_id != institution.id or not leader.has_role(ROLE_STUDENT):
        raise PermissionDenied("Only students within the institution can create teams.")

    cleaned_name = name.strip()
    cleaned_year = academic_year.strip()
    if not cleaned_name:
        raise ValidationError("Team name is required.")
    if not cleaned_year:
        raise ValidationError("Academic year is required.")

    already_in_team = (
        TeamMember.objects.select_for_update()
        .filter(
            institution=institution,
            student=leader,
            academic_year=cleaned_year,
            is_active=True,
        )
        .exists()
    )
    if already_in_team:
        raise ValidationError(
            f"You already belong to an active team for academic year {cleaned_year}."
        )

    try:
        team = Team.objects.create(
            institution=institution,
            name=cleaned_name,
            academic_year=cleaned_year,
            leader=leader,
            status=Team.Status.FORMING,
            is_cross_department=False,
        )
        TeamMember.objects.create(
            institution=institution,
            team=team,
            student=leader,
            role_in_team=TeamMember.RoleInTeam.LEADER,
            academic_year=cleaned_year,
            is_active=True,
        )
    except IntegrityError as exc:
        raise ValidationError(
            "Could not create team: name may already exist or you are already in a team."
        ) from exc

    create_audit_log(
        institution=institution,
        actor=leader,
        action="team_created",
        target=team,
        after={"name": team.name, "academic_year": team.academic_year},
        ip_address=ip_address,
    )
    return team


@transaction.atomic
def invite_student(
    *,
    team: Team,
    invited_by: CustomUser,
    invitee: CustomUser,
    ip_address: str | None = None,
) -> TeamInvitation:
    """Allows the team leader to invite another student from the same institution."""
    locked_team = Team.objects.select_for_update().get(id=team.id)
    if locked_team.status != Team.Status.FORMING:
        raise ValidationError("Cannot send invitations for a locked or disbanded team.")
    if invited_by.id != locked_team.leader_id:
        raise PermissionDenied("Only the team leader may invite new members.")
    if invitee.institution_id != locked_team.institution_id or not invitee.has_role(ROLE_STUDENT):
        raise ValidationError("Invitee must be an active student in the same institution.")
    if invitee.id == invited_by.id:
        raise ValidationError("You are already the leader of this team.")

    already_member = TeamMember.objects.filter(
        institution_id=locked_team.institution_id,
        student=invitee,
        academic_year=locked_team.academic_year,
        is_active=True,
    ).exists()
    if already_member:
        raise ValidationError("This student is already in an active team for this academic year.")

    try:
        invitation = TeamInvitation.objects.create(
            institution=locked_team.institution,
            team=locked_team,
            invited_by=invited_by,
            invitee=invitee,
            status=TeamInvitation.Status.PENDING,
        )
    except IntegrityError as exc:
        raise ValidationError("A pending invitation already exists for this student.") from exc

    send_notification(
        event="team_invitation",
        recipients=[invitee],
        title=f"Team invitation from {locked_team.name}",
        message=(
            f"{invited_by.get_full_name() or invited_by.username} invited you to join "
            f"team '{locked_team.name}' ({locked_team.academic_year})."
        ),
        context={"team_id": str(locked_team.id)},
    )
    create_audit_log(
        institution=locked_team.institution,
        actor=invited_by,
        action="team_invitation_sent",
        target=invitation,
        after={"team_id": str(locked_team.id), "invitee_id": str(invitee.id)},
        ip_address=ip_address,
    )
    return invitation


@transaction.atomic
def respond_invitation(
    *,
    invitation_id: uuid.UUID,
    student: CustomUser,
    accept: bool,
    ip_address: str | None = None,
) -> TeamInvitation:
    """Atomically accepts or declines a team invitation, preventing concurrent multi-team joins."""
    invitation = (
        TeamInvitation.objects.select_for_update()
        .select_related("team", "institution", "team__leader")
        .get(id=invitation_id, institution_id=student.institution_id)
    )
    if invitation.invitee_id != student.id:
        raise PermissionDenied("You may only respond to invitations addressed to you.")
    if invitation.status != TeamInvitation.Status.PENDING:
        raise ValidationError("This invitation has already been responded to.")

    team = Team.objects.select_for_update().get(id=invitation.team_id)

    if not accept:
        invitation.status = TeamInvitation.Status.DECLINED
        invitation.responded_at = timezone.now()
        invitation.save(update_fields=["status", "responded_at", "updated_at"])
        create_audit_log(
            institution=invitation.institution,
            actor=student,
            action="team_invitation_declined",
            target=invitation,
            after={"team_id": str(team.id)},
            ip_address=ip_address,
        )
        return invitation

    if team.status != Team.Status.FORMING:
        raise ValidationError("This team is already locked and cannot accept new members.")

    existing_membership = (
        TeamMember.objects.select_for_update()
        .filter(
            institution_id=team.institution_id,
            student_id=student.id,
            academic_year=team.academic_year,
            is_active=True,
        )
        .exists()
    )
    if existing_membership:
        raise ValidationError("You already belong to an active team for this academic year.")

    try:
        TeamMember.objects.create(
            institution=team.institution,
            team=team,
            student=student,
            role_in_team=TeamMember.RoleInTeam.MEMBER,
            academic_year=team.academic_year,
            is_active=True,
        )
    except IntegrityError as exc:
        raise ValidationError(
            "You already belong to an active team for this academic year."
        ) from exc

    now = timezone.now()
    invitation.status = TeamInvitation.Status.ACCEPTED
    invitation.responded_at = now
    invitation.save(update_fields=["status", "responded_at", "updated_at"])

    # Expire any competing pending invitations for the same student and academic year.
    TeamInvitation.objects.filter(
        institution_id=team.institution_id,
        invitee_id=student.id,
        team__academic_year=team.academic_year,
        status=TeamInvitation.Status.PENDING,
    ).exclude(id=invitation.id).update(status=TeamInvitation.Status.EXPIRED, responded_at=now)

    recompute_cross_department(team)

    member_name = student.get_full_name() or student.username
    send_notification(
        event="team_invitation",
        recipients=[team.leader],
        title=f"{member_name} joined {team.name}",
        message=f"{member_name} accepted your invitation to {team.name}.",
        context={"team_id": str(team.id)},
    )
    create_audit_log(
        institution=team.institution,
        actor=student,
        action="team_invitation_accepted",
        target=team,
        after={"member_id": str(student.id), "is_cross_department": team.is_cross_department},
        ip_address=ip_address,
    )
    return invitation


@transaction.atomic
def remove_member(
    *,
    team: Team,
    actor: CustomUser,
    target_student: CustomUser,
    ip_address: str | None = None,
) -> Team:
    """Removes a member from a forming team and recalculates cross-department status."""
    locked_team = Team.objects.select_for_update().get(id=team.id)
    if locked_team.status != Team.Status.FORMING:
        raise ValidationError("Cannot modify members of a locked or disbanded team.")

    is_coordinator = user_has_any_role(actor, (ROLE_COORDINATOR, ROLE_ADMIN))
    is_leader = actor.id == locked_team.leader_id
    is_self_leave = actor.id == target_student.id and target_student.id != locked_team.leader_id
    if not (is_coordinator or is_leader or is_self_leave):
        raise PermissionDenied("Only the team leader, coordinator, or the member leaving can act.")
    if target_student.id == locked_team.leader_id:
        raise ValidationError("The team leader cannot be removed from an active forming team.")

    membership = (
        TeamMember.objects.select_for_update()
        .filter(team=locked_team, student=target_student, is_active=True)
        .first()
    )
    if membership is None:
        raise ValidationError("Student is not an active member of this team.")

    membership.is_active = False
    membership.save(update_fields=["is_active", "updated_at"])
    recompute_cross_department(locked_team)

    create_audit_log(
        institution=locked_team.institution,
        actor=actor,
        action="team_member_removed",
        target=locked_team,
        after={"removed_student_id": str(target_student.id)},
        ip_address=ip_address,
    )
    return locked_team


@transaction.atomic
def lock_team(
    *,
    team: Team,
    actor: CustomUser,
    ip_address: str | None = None,
) -> Team:
    """Coordinator/Admin manual lock preventing further roster changes."""
    if not user_has_any_role(actor, (ROLE_COORDINATOR, ROLE_ADMIN)):
        raise PermissionDenied("Only coordinators or admins may manually lock teams.")
    return lock_team_after_allocation(
        team_id=team.id,
        institution_id=team.institution_id,
        actor=actor,
        ip_address=ip_address,
    )


@transaction.atomic
def lock_team_after_allocation(
    *,
    team_id: uuid.UUID,
    institution_id: uuid.UUID,
    actor: CustomUser | None = None,
    ip_address: str | None = None,
) -> Team:
    """Exposed cross-app transition called by allocations when committing assignments."""
    team = Team.objects.select_for_update().get(id=team_id, institution_id=institution_id)
    if team.status == Team.Status.LOCKED:
        return team
    if team.status != Team.Status.FORMING:
        raise ValidationError("Only forming teams can be locked.")
    team.status = Team.Status.LOCKED
    team.locked_at = timezone.now()
    team.save(update_fields=["status", "locked_at", "updated_at"])
    create_audit_log(
        institution=team.institution,
        actor=actor,
        action="team_locked",
        target=team,
        after={"status": team.status},
        ip_address=ip_address,
    )
    return team
