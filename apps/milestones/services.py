"""Business logic, upload validation, and exposed cross-app interfaces for Milestones."""

import uuid
from dataclasses import dataclass
from datetime import date, timedelta

from django.core.exceptions import PermissionDenied, ValidationError
from django.db import transaction
from django.db.models import Max
from django.utils import timezone

from apps.accounts.models import CustomUser
from apps.accounts.roles import ROLE_ADMIN, ROLE_COORDINATOR
from apps.allocations.services import (
    get_allocation_dto,
    get_allocation_notification_targets,
    is_user_allocated_supervisor,
)
from apps.common.permissions import user_has_any_role
from apps.common.services import create_audit_log, send_notification
from apps.common.storage import (
    compute_sha256,
    generate_presigned_download_url,
    validate_uploaded_file,
)
from apps.milestones.models import Deliverable, DeliverableVersion, Milestone, MilestoneTemplate
from apps.milestones.permissions import (
    can_user_approve_milestone,
    can_user_submit_deliverable,
    can_user_view_allocation_artifacts,
)
from apps.milestones.signals import deliverable_version_submitted

DELIVERABLE_MAX_BYTES = 50 * 1024 * 1024  # 50 MB
DELIVERABLE_ALLOWED_MIMES = (
    "application/pdf",
    "application/zip",
    "application/x-zip-compressed",
    "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    "application/vnd.openxmlformats-officedocument.presentationml.presentation",
    "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    "application/gzip",
    "application/x-gzip",
    "image/png",
    "image/jpeg",
    "text/plain",
    "text/csv",
)


@dataclass(frozen=True)
class DeliverableVersionDTO:
    """Exposed cross-app representation consumed by Similarity and Evaluation modules."""

    id: uuid.UUID
    institution_id: uuid.UUID
    deliverable_id: uuid.UUID
    milestone_id: uuid.UUID
    allocation_id: uuid.UUID
    original_filename: str
    mime_type: str
    file_size: int
    version_number: int
    checksum: str
    deliverable_type: str


def _to_version_dto(version: DeliverableVersion) -> DeliverableVersionDTO:
    return DeliverableVersionDTO(
        id=version.id,
        institution_id=version.institution_id,
        deliverable_id=version.deliverable_id,
        milestone_id=version.deliverable.milestone_id,
        allocation_id=version.deliverable.milestone.allocation_id,
        original_filename=version.original_filename,
        mime_type=version.mime_type,
        file_size=version.file_size,
        version_number=version.version_number,
        checksum=version.checksum,
        deliverable_type=version.deliverable.deliverable_type,
    )


def get_deliverable_version_dto(
    *, version_id: uuid.UUID, institution_id: uuid.UUID
) -> DeliverableVersionDTO | None:
    """Exposed cross-app read interface for Phase 5 similarity and Phase 6 evaluations."""
    version = (
        DeliverableVersion.objects.for_institution(institution_id)
        .select_related("deliverable", "deliverable__milestone")
        .filter(id=version_id)
        .first()
    )
    if version is None:
        return None
    return _to_version_dto(version)


def open_deliverable_version_bytes(*, version_id: uuid.UUID, institution_id: uuid.UUID) -> bytes:
    """Safely reads stored artifact bytes for automated background inspection."""
    version = (
        DeliverableVersion.objects.for_institution(institution_id).filter(id=version_id).first()
    )
    if version is None:
        raise ValidationError("Deliverable version not found.")
    with version.file.open("rb") as fh:
        return fh.read()


def list_corpus_version_dtos(
    *,
    institution_id: uuid.UUID,
    exclude_version_id: uuid.UUID | None = None,
    exclude_allocation_id: uuid.UUID | None = None,
    limit: int = 100,
) -> list[DeliverableVersionDTO]:
    """Returns prior institutional deliverable DTOs for similarity comparison."""
    qs = (
        DeliverableVersion.objects.for_institution(institution_id)
        .select_related("deliverable", "deliverable__milestone")
        .order_by("-submitted_at")
    )
    if exclude_version_id is not None:
        qs = qs.exclude(id=exclude_version_id)
    if exclude_allocation_id is not None:
        qs = qs.exclude(deliverable__milestone__allocation_id=exclude_allocation_id)
    return [_to_version_dto(v) for v in qs[:limit]]


def _can_initialize_milestones(user: CustomUser, allocation_id: uuid.UUID) -> bool:
    if not user.institution_id:
        return False
    if user_has_any_role(user, (ROLE_COORDINATOR, ROLE_ADMIN)):
        return True
    return is_user_allocated_supervisor(allocation_id=allocation_id, user=user)


@transaction.atomic
def apply_template_to_allocation(
    *,
    allocation_id: uuid.UUID,
    template_id: uuid.UUID,
    start_date: date,
    actor: CustomUser,
    ip_address: str | None = None,
) -> list[Milestone]:
    """Instantiates milestones and deliverables from a programme template for an allocation."""
    if not actor.institution_id:
        raise PermissionDenied("Institution context is required.")
    dto = get_allocation_dto(allocation_id=allocation_id, institution_id=actor.institution_id)
    if dto is None:
        raise ValidationError("Project allocation not found in your institution.")
    if not _can_initialize_milestones(actor, allocation_id):
        raise PermissionDenied(
            "Only coordinators, admins, or the assigned supervisor can apply milestone templates."
        )

    template = (
        MilestoneTemplate.objects.for_institution(actor.institution_id)
        .filter(id=template_id, is_active=True)
        .first()
    )
    if template is None:
        raise ValidationError("Active milestone template not found in your institution.")

    created_milestones: list[Milestone] = []
    for item in template.milestones_json or []:
        offset_days = int(item.get("offset_days", 14))
        milestone = Milestone.objects.create(
            institution_id=actor.institution_id,
            allocation_id=allocation_id,
            title=item["title"],
            description=item.get("description", ""),
            due_date=start_date + timedelta(days=offset_days),
            status=Milestone.Status.PENDING,
        )
        for deliv_spec in item.get("deliverables", []):
            Deliverable.objects.create(
                institution_id=actor.institution_id,
                milestone=milestone,
                title=deliv_spec["title"],
                description=deliv_spec.get("description", ""),
                deliverable_type=deliv_spec.get(
                    "deliverable_type", Deliverable.DeliverableType.DOCUMENT
                ),
            )
        created_milestones.append(milestone)

    create_audit_log(
        institution=actor.institution,
        actor=actor,
        action="milestone_template_applied",
        target=template,
        after={
            "allocation_id": str(allocation_id),
            "milestones_created": len(created_milestones),
        },
        ip_address=ip_address,
    )
    return created_milestones


@transaction.atomic
def create_milestone(
    *,
    allocation_id: uuid.UUID,
    title: str,
    due_date: date,
    actor: CustomUser,
    description: str = "",
    deliverable_specs: list[dict[str, str]] | None = None,
    ip_address: str | None = None,
) -> Milestone:
    """Creates a custom milestone and optional deliverable slots for an allocation."""
    if not actor.institution_id:
        raise PermissionDenied("Institution context is required.")
    dto = get_allocation_dto(allocation_id=allocation_id, institution_id=actor.institution_id)
    if dto is None:
        raise ValidationError("Project allocation not found in your institution.")
    if not _can_initialize_milestones(actor, allocation_id):
        raise PermissionDenied("Only assigned supervisor or coordinator can add milestones.")

    milestone = Milestone.objects.create(
        institution_id=actor.institution_id,
        allocation_id=allocation_id,
        title=title.strip(),
        description=description.strip(),
        due_date=due_date,
        status=Milestone.Status.PENDING,
    )
    specs = deliverable_specs or [
        {"title": f"{milestone.title} Submission", "deliverable_type": "document"}
    ]
    for spec in specs:
        Deliverable.objects.create(
            institution_id=actor.institution_id,
            milestone=milestone,
            title=spec["title"],
            description=spec.get("description", ""),
            deliverable_type=spec.get("deliverable_type", Deliverable.DeliverableType.DOCUMENT),
        )

    create_audit_log(
        institution=actor.institution,
        actor=actor,
        action="milestone_created",
        target=milestone,
        after={"allocation_id": str(allocation_id), "due_date": str(due_date)},
        ip_address=ip_address,
    )
    return milestone


@transaction.atomic
def submit_deliverable_version(
    *,
    deliverable_id: uuid.UUID,
    user: CustomUser,
    uploaded_file,
    ip_address: str | None = None,
) -> DeliverableVersion:
    """Atomically validates and stores an immutable deliverable submission version."""
    if not user.institution_id:
        raise PermissionDenied("Institution context is required.")
    if uploaded_file is None:
        raise ValidationError("Please attach a file to submit.")

    deliverable = (
        Deliverable.objects.select_for_update()
        .select_related("milestone", "milestone__allocation", "institution")
        .filter(id=deliverable_id, institution_id=user.institution_id)
        .first()
    )
    if deliverable is None:
        raise ValidationError("Deliverable not found in your institution.")

    if not can_user_submit_deliverable(user, deliverable.milestone.allocation_id):
        raise PermissionDenied("Only members of the allocated team can submit deliverables.")

    if deliverable.milestone.status == Milestone.Status.APPROVED:
        raise ValidationError("Cannot submit new versions after the milestone has been approved.")

    validate_uploaded_file(
        uploaded_file,
        allowed_mimes=DELIVERABLE_ALLOWED_MIMES,
        max_bytes=DELIVERABLE_MAX_BYTES,
    )

    checksum = compute_sha256(uploaded_file)
    latest_version = (
        DeliverableVersion.objects.filter(deliverable=deliverable).aggregate(
            max_v=Max("version_number")
        )["max_v"]
        or 0
    )
    next_version = latest_version + 1
    filename = getattr(uploaded_file, "name", "submission.bin").replace("\\", "/").split("/")[-1]
    mime_type = getattr(uploaded_file, "content_type", "") or "application/octet-stream"

    version = DeliverableVersion.objects.create(
        institution=deliverable.institution,
        deliverable=deliverable,
        submitted_by=user,
        file=uploaded_file,
        original_filename=filename[:255],
        file_size=uploaded_file.size,
        mime_type=mime_type[:150],
        version_number=next_version,
        checksum=checksum,
    )

    milestone = deliverable.milestone
    if milestone.status in (Milestone.Status.PENDING, Milestone.Status.OVERDUE):
        milestone.status = Milestone.Status.SUBMITTED
        milestone.save(update_fields=["status", "updated_at"])

    create_audit_log(
        institution=deliverable.institution,
        actor=user,
        action="deliverable_submitted",
        target=version,
        after={
            "deliverable_id": str(deliverable.id),
            "version_number": version.version_number,
            "checksum": version.checksum,
        },
        ip_address=ip_address,
    )

    _, supervisor = get_allocation_notification_targets(
        allocation_id=milestone.allocation_id,
        institution_id=deliverable.institution_id,
    )
    if supervisor is not None:
        send_notification(
            event="deliverable_submitted",
            recipients=[supervisor],
            title=f"Deliverable Submitted: {deliverable.title} (v{version.version_number})",
            message=(
                f"{user.get_full_name() or user.username} uploaded version "
                f"{version.version_number} for '{milestone.title}'."
            ),
            context={
                "milestone_id": str(milestone.id),
                "deliverable_id": str(deliverable.id),
                "version_id": str(version.id),
            },
        )

    transaction.on_commit(
        lambda: deliverable_version_submitted.send(
            sender=DeliverableVersion,
            version_id=version.id,
            institution_id=version.institution_id,
        )
    )
    return version


@transaction.atomic
def approve_milestone(
    *,
    milestone_id: uuid.UUID,
    actor: CustomUser,
    ip_address: str | None = None,
) -> Milestone:
    """Marks a milestone approved (supervisor or coordinator/admin only) and notifies team."""
    if not actor.institution_id:
        raise PermissionDenied("Institution context is required.")

    milestone = (
        Milestone.objects.select_for_update()
        .select_related("institution")
        .filter(id=milestone_id, institution_id=actor.institution_id)
        .first()
    )
    if milestone is None:
        raise ValidationError("Milestone not found in your institution.")

    if not can_user_approve_milestone(actor, milestone.allocation_id):
        raise PermissionDenied(
            "Only the assigned supervisor or coordinator can approve milestones."
        )

    if milestone.status == Milestone.Status.APPROVED:
        return milestone

    before_status = milestone.status
    milestone.status = Milestone.Status.APPROVED
    milestone.completed_at = timezone.now()
    milestone.save(update_fields=["status", "completed_at", "updated_at"])

    create_audit_log(
        institution=milestone.institution,
        actor=actor,
        action="milestone_approved",
        target=milestone,
        before={"status": before_status},
        after={"status": milestone.status},
        ip_address=ip_address,
    )

    members, _ = get_allocation_notification_targets(
        allocation_id=milestone.allocation_id,
        institution_id=milestone.institution_id,
    )
    send_notification(
        event="milestone_approved",
        recipients=members,
        title=f"Milestone Approved: {milestone.title}",
        message=f"Milestone '{milestone.title}' has been approved.",
        context={"milestone_id": str(milestone.id)},
    )
    return milestone


def get_authorized_download_url(
    *,
    version_id: uuid.UUID,
    user: CustomUser,
    ip_address: str | None = None,
) -> tuple[DeliverableVersion, str | None]:
    """Authorizes access and returns (DeliverableVersion, presigned_url_or_None)."""
    if not user.institution_id:
        raise PermissionDenied("Institution context is required.")

    version = (
        DeliverableVersion.objects.for_institution(user.institution_id)
        .select_related("institution", "deliverable", "deliverable__milestone")
        .filter(id=version_id)
        .first()
    )
    if version is None:
        raise ValidationError("Deliverable version not found.")

    if not can_user_view_allocation_artifacts(user, version.deliverable.milestone.allocation_id):
        raise PermissionDenied("You are not authorized to download this deliverable.")

    create_audit_log(
        institution=version.institution,
        actor=user,
        action="deliverable_downloaded",
        target=version,
        after={"version_number": version.version_number},
        ip_address=ip_address,
    )
    return version, generate_presigned_download_url(version.file)


@transaction.atomic
def mark_overdue_milestones_service(*, reference_date: date | None = None) -> int:
    """Transitions pending milestones past due_date to overdue and notifies stakeholders."""
    today = reference_date or timezone.localdate()
    overdue_milestones = list(
        Milestone.objects.select_for_update()
        .filter(status=Milestone.Status.PENDING, due_date__lt=today)
        .select_related("institution")
    )
    if not overdue_milestones:
        return 0

    for milestone in overdue_milestones:
        milestone.status = Milestone.Status.OVERDUE
        milestone.save(update_fields=["status", "updated_at"])

        members, supervisor = get_allocation_notification_targets(
            allocation_id=milestone.allocation_id,
            institution_id=milestone.institution_id,
        )
        recipients = list(members)
        if supervisor is not None:
            recipients.append(supervisor)
        send_notification(
            event="milestone_overdue",
            recipients=recipients,
            title=f"Milestone Overdue: {milestone.title}",
            message=(
                f"Milestone '{milestone.title}' was due on {milestone.due_date} "
                "and is now marked overdue."
            ),
            context={"milestone_id": str(milestone.id)},
        )
    return len(overdue_milestones)
