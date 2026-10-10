"""Business logic and cross-app interfaces for Problem Statement Marketplace."""

import uuid
from dataclasses import dataclass

from django.core.exceptions import PermissionDenied, ValidationError
from django.db import transaction
from django.utils import timezone

from apps.accounts.models import CustomUser
from apps.accounts.roles import (
    ROLE_ADMIN,
    ROLE_COORDINATOR,
    ROLE_SPONSOR,
    ROLE_STUDENT,
)
from apps.common.models import Institution
from apps.common.permissions import user_has_any_role
from apps.common.services import create_audit_log, send_notification
from apps.problems.models import ProblemStatement
from apps.problems.permissions import PROBLEM_CURATOR_ROLES, PROBLEM_SUBMITTER_ROLES
from apps.sponsors.services import get_sponsor_for_user, is_sponsor_verified

LOCKED_STATUSES = (ProblemStatement.Status.ALLOCATED, ProblemStatement.Status.ARCHIVED)


@dataclass(frozen=True)
class ProblemSummaryDTO:
    id: uuid.UUID
    title: str
    status: str
    sponsor_id: uuid.UUID | None
    institution_id: uuid.UUID
    min_team_size: int
    max_team_size: int


def get_problem_summary(
    *, problem_id: uuid.UUID, institution_id: uuid.UUID
) -> ProblemSummaryDTO | None:
    """Exposed cross-app read interface for sponsors and allocations."""
    problem = ProblemStatement.objects.for_institution(institution_id).filter(id=problem_id).first()
    if problem is None:
        return None
    return ProblemSummaryDTO(
        id=problem.id,
        title=problem.title,
        status=problem.status,
        sponsor_id=problem.sponsor_id,
        institution_id=problem.institution_id,
        min_team_size=problem.min_team_size,
        max_team_size=problem.max_team_size,
    )


def _validate_team_sizes(min_size: int, max_size: int) -> None:
    if min_size < 1 or max_size < 1:
        raise ValidationError("Team sizes must be at least 1.")
    if min_size > max_size:
        raise ValidationError("Minimum team size cannot exceed maximum team size.")


@transaction.atomic
def create_problem(
    *,
    institution: Institution,
    submitted_by: CustomUser,
    data: dict,
    ip_address: str | None = None,
) -> ProblemStatement:
    """Creates a draft problem statement for faculty or an onboarded sponsor."""
    if not user_has_any_role(submitted_by, PROBLEM_SUBMITTER_ROLES):
        raise PermissionDenied("Your role is not permitted to create problem statements.")

    min_size = data.get("min_team_size", 2)
    max_size = data.get("max_team_size", 5)
    _validate_team_sizes(min_size, max_size)

    sponsor_id = None
    is_sponsored = bool(data.get("is_sponsored", False))

    if submitted_by.has_role(ROLE_SPONSOR):
        sponsor_dto = get_sponsor_for_user(submitted_by)
        if sponsor_dto is None:
            raise ValidationError("Complete sponsor onboarding before proposing a problem.")
        sponsor_id = sponsor_dto.id
        is_sponsored = True

    problem = ProblemStatement.objects.create(
        institution=institution,
        submitted_by=submitted_by,
        sponsor_id=sponsor_id,
        is_sponsored=is_sponsored,
        title=data["title"],
        description=data["description"],
        department=data["department"],
        tags=data.get("tags", []),
        required_skills=data.get("required_skills", []),
        min_team_size=min_size,
        max_team_size=max_size,
        academic_year=data["academic_year"],
        status=ProblemStatement.Status.DRAFT,
    )
    create_audit_log(
        institution=institution,
        actor=submitted_by,
        action="problem_created",
        target=problem,
        after={"title": problem.title, "status": problem.status},
        ip_address=ip_address,
    )
    return problem


@transaction.atomic
def update_problem(
    *,
    problem_id: uuid.UUID,
    actor: CustomUser,
    data: dict,
    override_reason: str = "",
    ip_address: str | None = None,
) -> ProblemStatement:
    """Updates a problem statement while protecting allocated/archived problems."""
    problem = ProblemStatement.objects.select_for_update().get(
        id=problem_id, institution=actor.institution
    )
    is_curator = user_has_any_role(actor, PROBLEM_CURATOR_ROLES)

    if not is_curator and problem.submitted_by_id != actor.id:
        raise PermissionDenied("You can only edit your own problem statements.")
    if not is_curator and problem.status != ProblemStatement.Status.DRAFT:
        raise ValidationError("Only draft problems can be edited by the author.")
    if problem.status in LOCKED_STATUSES and not is_curator:
        raise ValidationError("Allocated or archived problem statements cannot be modified.")

    min_size = data.get("min_team_size", problem.min_team_size)
    max_size = data.get("max_team_size", problem.max_team_size)
    _validate_team_sizes(min_size, max_size)

    before = {"title": problem.title, "status": problem.status}
    for field in (
        "title",
        "description",
        "department",
        "tags",
        "required_skills",
        "min_team_size",
        "max_team_size",
        "academic_year",
    ):
        if field in data:
            setattr(problem, field, data[field])
    problem.save()

    create_audit_log(
        institution=problem.institution,
        actor=actor,
        action="problem_override_updated"
        if problem.status in LOCKED_STATUSES
        else "problem_updated",
        target=problem,
        before=before,
        after={"title": problem.title, "override_reason": override_reason},
        ip_address=ip_address,
    )
    return problem


@transaction.atomic
def submit_problem(
    *,
    problem_id: uuid.UUID,
    actor: CustomUser,
    ip_address: str | None = None,
) -> ProblemStatement:
    """Submits a draft problem for coordinator review; enforces sponsor verification."""
    problem = ProblemStatement.objects.select_for_update().get(
        id=problem_id, institution=actor.institution
    )
    is_curator = user_has_any_role(actor, PROBLEM_CURATOR_ROLES)
    if not is_curator and problem.submitted_by_id != actor.id:
        raise PermissionDenied("You can only submit your own problem statements.")
    if problem.status != ProblemStatement.Status.DRAFT:
        raise ValidationError("Only draft problem statements can be submitted for review.")
    if problem.is_sponsored and not is_sponsor_verified(problem.sponsor_id):
        raise ValidationError("Sponsor organization must be verified before submitting problems.")

    problem.status = ProblemStatement.Status.SUBMITTED
    problem.save(update_fields=["status", "updated_at"])

    create_audit_log(
        institution=problem.institution,
        actor=actor,
        action="problem_submitted",
        target=problem,
        before={"status": ProblemStatement.Status.DRAFT},
        after={"status": problem.status},
        ip_address=ip_address,
    )
    return problem


@transaction.atomic
def approve_problem(
    *,
    problem_id: uuid.UUID,
    actor: CustomUser,
    notes: str = "",
    ip_address: str | None = None,
) -> ProblemStatement:
    """Approves a submitted problem statement (Coordinator/Admin only)."""
    if not user_has_any_role(actor, PROBLEM_CURATOR_ROLES):
        raise PermissionDenied("Only Project Coordinators or Administrators can approve problems.")

    problem = ProblemStatement.objects.select_for_update().get(
        id=problem_id, institution=actor.institution
    )
    if problem.status != ProblemStatement.Status.SUBMITTED:
        raise ValidationError("Only submitted problem statements can be approved.")

    problem.status = ProblemStatement.Status.APPROVED
    if notes:
        problem.curator_notes = notes
    problem.save(update_fields=["status", "curator_notes", "updated_at"])

    create_audit_log(
        institution=problem.institution,
        actor=actor,
        action="problem_approved",
        target=problem,
        before={"status": ProblemStatement.Status.SUBMITTED},
        after={"status": problem.status, "notes": notes},
        ip_address=ip_address,
    )
    return problem


@transaction.atomic
def reject_problem(
    *,
    problem_id: uuid.UUID,
    actor: CustomUser,
    notes: str,
    ip_address: str | None = None,
) -> ProblemStatement:
    """Returns a submitted or approved problem back to draft with curator feedback."""
    if not user_has_any_role(actor, PROBLEM_CURATOR_ROLES):
        raise PermissionDenied("Only Project Coordinators or Administrators can reject problems.")
    if not notes.strip():
        raise ValidationError("Curator notes are required when requesting changes.")

    problem = ProblemStatement.objects.select_for_update().get(
        id=problem_id, institution=actor.institution
    )
    if problem.status not in (ProblemStatement.Status.SUBMITTED, ProblemStatement.Status.APPROVED):
        raise ValidationError("Only submitted or approved problems can be returned to draft.")

    prev_status = problem.status
    problem.status = ProblemStatement.Status.DRAFT
    problem.curator_notes = notes
    problem.save(update_fields=["status", "curator_notes", "updated_at"])

    create_audit_log(
        institution=problem.institution,
        actor=actor,
        action="problem_rejected",
        target=problem,
        before={"status": prev_status},
        after={"status": problem.status, "notes": notes},
        ip_address=ip_address,
    )
    send_notification(
        event="problem_changes_requested",
        recipients=[problem.submitted_by],
        title=f"Changes requested: {problem.title}",
        message=notes,
        context={"problem_id": str(problem.id)},
    )
    return problem


@transaction.atomic
def publish_problem(
    *,
    problem_id: uuid.UUID,
    actor: CustomUser,
    ip_address: str | None = None,
) -> ProblemStatement:
    """Publishes an approved problem to the marketplace and notifies matching students."""
    if not user_has_any_role(actor, (ROLE_COORDINATOR, ROLE_ADMIN)):
        raise PermissionDenied("Only Project Coordinators or Administrators can publish problems.")

    problem = ProblemStatement.objects.select_for_update().get(
        id=problem_id, institution=actor.institution
    )
    if problem.status != ProblemStatement.Status.APPROVED:
        raise ValidationError("Problem must be approved before publishing.")

    problem.status = ProblemStatement.Status.PUBLISHED
    problem.published_at = timezone.now()
    problem.save(update_fields=["status", "published_at", "updated_at"])

    create_audit_log(
        institution=problem.institution,
        actor=actor,
        action="problem_published",
        target=problem,
        before={"status": ProblemStatement.Status.APPROVED},
        after={"status": problem.status},
        ip_address=ip_address,
    )

    # Notify students in the institution whose department or expertise overlaps
    students = CustomUser.objects.filter(
        institution=problem.institution,
        is_active=True,
        groups__name=ROLE_STUDENT,
    ).distinct()
    required = {s.lower() for s in (problem.required_skills or [])}
    matching_recipients = [
        stu
        for stu in students
        if stu.department.lower() == problem.department.lower()
        or (required and required.intersection({e.lower() for e in (stu.expertise_areas or [])}))
    ]
    if matching_recipients:
        skills_str = ", ".join(problem.required_skills)
        send_notification(
            event="problem_published",
            recipients=matching_recipients,
            title=f"New Capstone Problem Published: {problem.title}",
            message=f"Department: {problem.department}. Skills: {skills_str}.",
            context={"problem_id": str(problem.id)},
        )

    return problem


@transaction.atomic
def mark_problem_allocated(*, problem_id: uuid.UUID, institution_id: uuid.UUID) -> ProblemStatement:
    """Exposed cross-app transition called by allocations when a problem is assigned."""
    problem = ProblemStatement.objects.select_for_update().get(
        id=problem_id, institution_id=institution_id
    )
    if problem.status != ProblemStatement.Status.PUBLISHED:
        raise ValidationError("Only published problems can be marked allocated.")
    problem.status = ProblemStatement.Status.ALLOCATED
    problem.save(update_fields=["status", "updated_at"])
    return problem


@dataclass(frozen=True)
class AllocationProblemDTO:
    """Exposed cross-app problem specification consumed by the allocation solver."""

    id: uuid.UUID
    title: str
    department: str
    required_skills: tuple[str, ...]
    tags: tuple[str, ...]
    min_team_size: int
    max_team_size: int
    academic_year: str


def get_published_problems_for_allocation(
    *,
    institution_id: uuid.UUID,
    academic_year: str,
    lock_rows: bool = False,
) -> list[AllocationProblemDTO]:
    """Returns published problems for an academic year, optionally row-locked for allocation."""
    qs = ProblemStatement.objects.for_institution(institution_id).filter(
        academic_year=academic_year,
        status=ProblemStatement.Status.PUBLISHED,
    )
    qs = qs.order_by("id").select_for_update() if lock_rows else qs.order_by("title", "id")
    return [
        AllocationProblemDTO(
            id=problem.id,
            title=problem.title,
            department=problem.department,
            required_skills=tuple(problem.required_skills or []),
            tags=tuple(problem.tags or []),
            min_team_size=problem.min_team_size,
            max_team_size=problem.max_team_size,
            academic_year=problem.academic_year,
        )
        for problem in qs
    ]


@transaction.atomic
def release_problem_to_published(
    *, problem_id: uuid.UUID, institution_id: uuid.UUID
) -> ProblemStatement:
    """Returns an allocated problem back to published status during manual adjustment."""
    problem = ProblemStatement.objects.select_for_update().get(
        id=problem_id, institution_id=institution_id
    )
    if problem.status == ProblemStatement.Status.ALLOCATED:
        problem.status = ProblemStatement.Status.PUBLISHED
        problem.save(update_fields=["status", "updated_at"])
    return problem
