"""Transactional allocation engine orchestration and cross-app read interfaces."""

import uuid
from dataclasses import dataclass

from django.core.exceptions import PermissionDenied, ValidationError
from django.db import transaction
from django.db.models import Count

from apps.accounts.models import CustomUser
from apps.accounts.roles import ROLE_ADMIN, ROLE_COORDINATOR, ROLE_SUPERVISOR
from apps.accounts.services import get_supervisor_dtos, get_user_in_institution
from apps.allocations.models import ProjectAllocation, TeamPreference
from apps.allocations.solver import (
    ProblemInput,
    SupervisorInput,
    TeamInput,
    solve_allocations,
)
from apps.common.models import Institution
from apps.common.permissions import user_has_any_role
from apps.common.services import create_audit_log, send_notification
from apps.problems.services import (
    get_problem_summary,
    get_published_problems_for_allocation,
    mark_problem_allocated,
    release_problem_to_published,
)
from apps.sponsors.services import get_sponsor_for_user, is_sponsor_verified
from apps.teams.services import (
    get_team_member_ids,
    get_team_profile_dto,
    get_teams_for_allocation,
    is_user_team_leader,
    is_user_team_member,
    lock_team_after_allocation,
)


@dataclass(frozen=True)
class AllocationAssignmentSummary:
    team_id: str
    team_name: str
    problem_id: str
    problem_title: str
    supervisor_id: str | None
    supervisor_name: str | None
    preference_rank: int | None
    score: float


@dataclass(frozen=True)
class AllocationRunReport:
    academic_year: str
    dry_run: bool
    assigned_count: int
    unassigned_count: int
    assignments: tuple[AllocationAssignmentSummary, ...]
    unassigned: tuple[dict[str, str], ...]
    unmatched_problem_ids: tuple[str, ...]


@dataclass(frozen=True)
class AllocationDTO:
    """Exposed cross-app read interface for Milestones, Submissions, and Reviews."""

    id: uuid.UUID
    institution_id: uuid.UUID
    team_id: uuid.UUID
    problem_statement_id: uuid.UUID
    supervisor_id: uuid.UUID | None
    academic_year: str
    status: str


def get_allocation_dto(
    *, allocation_id: uuid.UUID, institution_id: uuid.UUID
) -> AllocationDTO | None:
    alloc = (
        ProjectAllocation.objects.for_institution(institution_id).filter(id=allocation_id).first()
    )
    if alloc is None:
        return None
    return AllocationDTO(
        id=alloc.id,
        institution_id=alloc.institution_id,
        team_id=alloc.team_id,
        problem_statement_id=alloc.problem_statement_id,
        supervisor_id=alloc.supervisor_id,
        academic_year=alloc.academic_year,
        status=alloc.status,
    )


def is_user_in_allocated_team(*, allocation_id: uuid.UUID, user: CustomUser) -> bool:
    if not user.is_authenticated or not user.institution_id:
        return False
    dto = get_allocation_dto(allocation_id=allocation_id, institution_id=user.institution_id)
    if dto is None:
        return False
    return is_user_team_member(team_id=dto.team_id, user=user)


def is_user_allocated_supervisor(*, allocation_id: uuid.UUID, user: CustomUser) -> bool:
    if not user.is_authenticated or not user.institution_id:
        return False
    return ProjectAllocation.objects.filter(
        id=allocation_id,
        institution_id=user.institution_id,
        supervisor_id=user.id,
        status=ProjectAllocation.Status.ACTIVE,
    ).exists()


def is_user_allocation_sponsor(*, allocation_id: uuid.UUID, user: CustomUser) -> bool:
    """Returns True only if user is the verified sponsor owning this allocation's problem."""
    if not user.is_authenticated or not user.institution_id:
        return False
    sponsor = get_sponsor_for_user(user)
    if sponsor is None or not sponsor.is_verified:
        return False
    dto = get_allocation_dto(allocation_id=allocation_id, institution_id=user.institution_id)
    if dto is None:
        return False
    summary = get_problem_summary(
        problem_id=dto.problem_statement_id,
        institution_id=user.institution_id,
    )
    if summary is None or summary.sponsor_id != sponsor.id:
        return False
    return is_sponsor_verified(sponsor.id)


def get_allocation_notification_targets(
    *, allocation_id: uuid.UUID, institution_id: uuid.UUID
) -> tuple[list[CustomUser], CustomUser | None]:
    """Exposed helper returning team member users and assigned supervisor for an allocation."""
    dto = get_allocation_dto(allocation_id=allocation_id, institution_id=institution_id)
    if dto is None:
        return [], None
    member_ids = get_team_member_ids(team_id=dto.team_id, institution_id=institution_id)
    members = list(CustomUser.objects.filter(id__in=member_ids, is_active=True))
    supervisor = (
        get_user_in_institution(user_id=dto.supervisor_id, institution_id=institution_id)
        if dto.supervisor_id
        else None
    )
    return members, supervisor


def get_allocations_for_sponsor(user: CustomUser) -> list[ProjectAllocation]:
    """Returns active allocations whose problem belongs to the logged-in sponsor."""
    sponsor = get_sponsor_for_user(user)
    if sponsor is None:
        return []
    return list(
        ProjectAllocation.objects.for_institution(user.institution_id)
        .filter(
            status=ProjectAllocation.Status.ACTIVE,
            problem_statement__sponsor_id=sponsor.id,
        )
        .select_related("team", "problem_statement", "supervisor")
    )


@transaction.atomic
def submit_preferences(
    *,
    team_id: uuid.UUID,
    actor: CustomUser,
    problem_ids_in_order: list[uuid.UUID],
    ip_address: str | None = None,
) -> list[TeamPreference]:
    """Allows a team leader to submit ordered project preferences for a forming team."""
    if not actor.institution_id:
        raise PermissionDenied("Institution context is required.")

    team_dto = get_team_profile_dto(team_id=team_id, institution_id=actor.institution_id)
    if team_dto is None:
        raise ValidationError("Team not found in your institution.")
    if not is_user_team_leader(team_id=team_id, user=actor):
        raise PermissionDenied("Only the team leader may submit project preferences.")
    if team_dto.status != "forming":
        raise ValidationError("Preferences cannot be modified once a team is locked.")
    if not problem_ids_in_order:
        raise ValidationError("Select at least one published problem statement.")

    seen: set[uuid.UUID] = set()
    ordered_unique: list[uuid.UUID] = []
    for pid in problem_ids_in_order:
        if pid in seen:
            raise ValidationError("Duplicate problem statements are not allowed in preferences.")
        summary = get_problem_summary(problem_id=pid, institution_id=actor.institution_id)
        if summary is None or summary.status != "published":
            raise ValidationError("All preferred problems must be published in your institution.")
        seen.add(pid)
        ordered_unique.append(pid)

    TeamPreference.objects.filter(institution_id=actor.institution_id, team_id=team_id).delete()
    created = [
        TeamPreference.objects.create(
            institution_id=actor.institution_id,
            team_id=team_id,
            problem_statement_id=pid,
            rank=index,
        )
        for index, pid in enumerate(ordered_unique, start=1)
    ]

    create_audit_log(
        institution=actor.institution,
        actor=actor,
        action="team_preferences_submitted",
        target=created[0].team,
        after={"problem_ids": [str(pid) for pid in ordered_unique]},
        ip_address=ip_address,
    )
    return created


def run_allocation(
    *,
    institution: Institution,
    actor: CustomUser,
    academic_year: str,
    dry_run: bool = False,
    allow_unranked_fallback: bool = True,
    ip_address: str | None = None,
) -> AllocationRunReport:
    """Runs deterministic bipartite allocation; commits atomically unless dry_run=True."""
    if actor.institution_id != institution.id or not user_has_any_role(
        actor, (ROLE_COORDINATOR, ROLE_ADMIN)
    ):
        raise PermissionDenied("Only coordinators or administrators may run allocations.")

    cleaned_year = academic_year.strip()
    if not cleaned_year:
        raise ValidationError("Academic year is required.")

    with transaction.atomic():
        lock_rows = not dry_run
        team_dtos = get_teams_for_allocation(
            institution_id=institution.id,
            academic_year=cleaned_year,
            lock_rows=lock_rows,
        )
        problem_dtos = get_published_problems_for_allocation(
            institution_id=institution.id,
            academic_year=cleaned_year,
            lock_rows=lock_rows,
        )
        supervisor_dtos = get_supervisor_dtos(
            institution_id=institution.id,
            lock_rows=lock_rows,
        )

        # Exclude teams that already have an active allocation to keep runs idempotent.
        already_allocated_team_ids = set(
            ProjectAllocation.objects.for_institution(institution.id)
            .filter(academic_year=cleaned_year, status=ProjectAllocation.Status.ACTIVE)
            .values_list("team_id", flat=True)
        )
        eligible_teams = [t for t in team_dtos if t.id not in already_allocated_team_ids]

        pref_rows = TeamPreference.objects.for_institution(institution.id).filter(
            team_id__in=[t.id for t in eligible_teams]
        )
        prefs_by_team: dict[str, dict[str, int]] = {}
        for pref in pref_rows:
            prefs_by_team.setdefault(str(pref.team_id), {})[str(pref.problem_statement_id)] = (
                pref.rank
            )

        existing_loads = dict(
            ProjectAllocation.objects.for_institution(institution.id)
            .filter(
                academic_year=cleaned_year,
                status=ProjectAllocation.Status.ACTIVE,
                supervisor_id__isnull=False,
            )
            .values("supervisor_id")
            .annotate(total=Count("id"))
            .values_list("supervisor_id", "total")
        )

        team_inputs = [
            TeamInput(
                id=str(t.id),
                name=t.name,
                size=t.member_count,
                departments=t.departments,
                skills=t.skills,
                preferences=prefs_by_team.get(str(t.id), {}),
            )
            for t in eligible_teams
        ]
        problem_inputs = [
            ProblemInput(
                id=str(p.id),
                title=p.title,
                department=p.department,
                required_skills=p.required_skills,
                tags=p.tags,
                min_team_size=p.min_team_size,
                max_team_size=p.max_team_size,
            )
            for p in problem_dtos
        ]
        supervisor_inputs = [
            SupervisorInput(
                id=str(s.id),
                full_name=s.full_name,
                department=s.department,
                expertise_areas=s.expertise_areas,
                max_slots=s.max_supervision_slots,
                current_load=existing_loads.get(s.id, 0),
            )
            for s in supervisor_dtos
        ]

        solver_result = solve_allocations(
            team_inputs,
            problem_inputs,
            supervisor_inputs,
            allow_unranked_fallback=allow_unranked_fallback,
        )

        team_name_map = {str(t.id): t.name for t in eligible_teams}
        problem_title_map = {str(p.id): p.title for p in problem_dtos}
        sup_name_map = {str(s.id): s.full_name for s in supervisor_dtos}

        summaries = tuple(
            AllocationAssignmentSummary(
                team_id=a.team_id,
                team_name=team_name_map[a.team_id],
                problem_id=a.problem_id,
                problem_title=problem_title_map[a.problem_id],
                supervisor_id=a.supervisor_id,
                supervisor_name=sup_name_map.get(a.supervisor_id) if a.supervisor_id else None,
                preference_rank=a.preference_rank,
                score=a.score,
            )
            for a in solver_result.assignments
        )
        unassigned_list = tuple(
            {"team_id": u.team_id, "team_name": u.team_name, "reason": u.reason}
            for u in solver_result.unassigned
        )

        if dry_run:
            return AllocationRunReport(
                academic_year=cleaned_year,
                dry_run=True,
                assigned_count=len(summaries),
                unassigned_count=len(unassigned_list),
                assignments=summaries,
                unassigned=unassigned_list,
                unmatched_problem_ids=solver_result.unmatched_problem_ids,
            )

        for assignment in solver_result.assignments:
            team_uuid = uuid.UUID(assignment.team_id)
            problem_uuid = uuid.UUID(assignment.problem_id)
            sup_uuid = uuid.UUID(assignment.supervisor_id) if assignment.supervisor_id else None

            ProjectAllocation.objects.create(
                institution=institution,
                team_id=team_uuid,
                problem_statement_id=problem_uuid,
                supervisor_id=sup_uuid,
                academic_year=cleaned_year,
                allocated_by=actor,
                allocation_method=ProjectAllocation.Method.AUTO,
                match_score=assignment.score,
                status=ProjectAllocation.Status.ACTIVE,
            )
            lock_team_after_allocation(
                team_id=team_uuid,
                institution_id=institution.id,
                actor=actor,
                ip_address=ip_address,
            )
            mark_problem_allocated(problem_id=problem_uuid, institution_id=institution.id)

            member_ids = get_team_member_ids(team_id=team_uuid, institution_id=institution.id)
            recipients = list(CustomUser.objects.filter(id__in=member_ids))
            problem_title = problem_title_map[assignment.problem_id]
            team_name = team_name_map[assignment.team_id]
            send_notification(
                event="allocation",
                recipients=recipients,
                title=f"Project Allocated: {problem_title}",
                message=(
                    f"Your team '{team_name}' has been allocated to '{problem_title}' "
                    f"for {cleaned_year}."
                ),
                context={"team_id": str(team_uuid), "problem_id": str(problem_uuid)},
            )
            if sup_uuid is not None:
                sup_user = get_user_in_institution(user_id=sup_uuid, institution_id=institution.id)
                if sup_user is not None:
                    send_notification(
                        event="allocation",
                        recipients=[sup_user],
                        title=f"New Supervision Assignment: {team_name}",
                        message=(
                            f"You have been assigned to supervise team '{team_name}' "
                            f"on '{problem_title}' ({cleaned_year})."
                        ),
                        context={"team_id": str(team_uuid), "problem_id": str(problem_uuid)},
                    )

        create_audit_log(
            institution=institution,
            actor=actor,
            action="allocation_run_committed",
            target=institution,
            after={
                "academic_year": cleaned_year,
                "assigned_count": len(summaries),
                "unassigned_count": len(unassigned_list),
            },
            ip_address=ip_address,
        )

        return AllocationRunReport(
            academic_year=cleaned_year,
            dry_run=False,
            assigned_count=len(summaries),
            unassigned_count=len(unassigned_list),
            assignments=summaries,
            unassigned=unassigned_list,
            unmatched_problem_ids=solver_result.unmatched_problem_ids,
        )


@transaction.atomic
def adjust_allocation(
    *,
    allocation_id: uuid.UUID,
    actor: CustomUser,
    new_problem_id: uuid.UUID | None = None,
    new_supervisor_id: uuid.UUID | None = None,
    notes: str = "",
    ip_address: str | None = None,
) -> ProjectAllocation:
    """Allows a Coordinator/Admin to manually override an active allocation with audit trail."""
    if not actor.institution_id or not user_has_any_role(actor, (ROLE_COORDINATOR, ROLE_ADMIN)):
        raise PermissionDenied("Only coordinators or administrators may adjust allocations.")

    allocation = (
        ProjectAllocation.objects.select_for_update()
        .select_related("institution", "team", "problem_statement")
        .get(id=allocation_id, institution_id=actor.institution_id)
    )
    if allocation.status != ProjectAllocation.Status.ACTIVE:
        raise ValidationError("Only active allocations can be adjusted.")

    before_snapshot = {
        "problem_statement_id": str(allocation.problem_statement_id),
        "supervisor_id": str(allocation.supervisor_id) if allocation.supervisor_id else None,
        "allocation_method": allocation.allocation_method,
        "notes": allocation.notes,
    }

    if new_problem_id is not None and new_problem_id != allocation.problem_statement_id:
        conflict = (
            ProjectAllocation.objects.for_institution(actor.institution_id)
            .filter(problem_statement_id=new_problem_id, status=ProjectAllocation.Status.ACTIVE)
            .exclude(id=allocation.id)
            .exists()
        )
        if conflict:
            raise ValidationError("Selected problem statement is already assigned to another team.")

        summary = get_problem_summary(
            problem_id=new_problem_id, institution_id=actor.institution_id
        )
        if summary is None or summary.status != "published":
            raise ValidationError("Target problem statement must be published.")

        old_problem_id = allocation.problem_statement_id
        release_problem_to_published(problem_id=old_problem_id, institution_id=actor.institution_id)
        mark_problem_allocated(problem_id=new_problem_id, institution_id=actor.institution_id)
        allocation.problem_statement_id = new_problem_id

    if new_supervisor_id is not None and new_supervisor_id != allocation.supervisor_id:
        supervisor = get_user_in_institution(
            user_id=new_supervisor_id, institution_id=actor.institution_id
        )
        if supervisor is None or not supervisor.has_role(ROLE_SUPERVISOR):
            raise ValidationError("Selected user is not an active supervisor in this institution.")
        current_load = (
            ProjectAllocation.objects.for_institution(actor.institution_id)
            .filter(
                academic_year=allocation.academic_year,
                status=ProjectAllocation.Status.ACTIVE,
                supervisor=supervisor,
            )
            .exclude(id=allocation.id)
            .count()
        )
        if current_load >= supervisor.max_supervision_slots:
            raise ValidationError("Selected supervisor has reached maximum supervision capacity.")
        allocation.supervisor = supervisor

    allocation.allocation_method = ProjectAllocation.Method.MANUAL
    allocation.allocated_by = actor
    if notes.strip():
        allocation.notes = notes.strip()
    allocation.save()

    after_snapshot = {
        "problem_statement_id": str(allocation.problem_statement_id),
        "supervisor_id": str(allocation.supervisor_id) if allocation.supervisor_id else None,
        "allocation_method": allocation.allocation_method,
        "notes": allocation.notes,
    }
    create_audit_log(
        institution=allocation.institution,
        actor=actor,
        action="allocation_adjusted",
        target=allocation,
        before=before_snapshot,
        after=after_snapshot,
        ip_address=ip_address,
    )

    member_ids = get_team_member_ids(
        team_id=allocation.team_id, institution_id=allocation.institution_id
    )
    send_notification(
        event="allocation",
        recipients=CustomUser.objects.filter(id__in=member_ids),
        title=f"Allocation Updated for {allocation.team.name}",
        message="Your capstone project allocation was updated by the coordinator.",
        context={"allocation_id": str(allocation.id)},
    )
    return allocation
