"""Business logic for Supervision Meeting Logs and Async Repository Linking."""

import uuid
from datetime import datetime
from urllib.parse import urlparse

from django.core.exceptions import PermissionDenied, ValidationError
from django.db import transaction
from django.utils import timezone

from apps.accounts.models import CustomUser
from apps.accounts.roles import ROLE_ADMIN, ROLE_COORDINATOR
from apps.allocations.services import (
    get_allocation_dto,
    get_allocation_notification_targets,
    is_user_allocated_supervisor,
    is_user_in_allocated_team,
)
from apps.common.permissions import user_has_any_role
from apps.common.services import create_audit_log, send_notification
from apps.supervision.models import MeetingLog, ProjectRepositoryLink


def _can_participate_in_project(user: CustomUser, allocation_id: uuid.UUID) -> bool:
    if not user.institution_id:
        return False
    if user_has_any_role(user, (ROLE_COORDINATOR, ROLE_ADMIN)):
        return True
    return is_user_allocated_supervisor(
        allocation_id=allocation_id, user=user
    ) or is_user_in_allocated_team(allocation_id=allocation_id, user=user)


def extract_github_repo_slug(repo_url: str) -> str:
    """Extracts 'owner/repo' from a GitHub HTTPS URL safely."""
    parsed = urlparse(repo_url.strip())
    if parsed.scheme not in ("http", "https") or "github.com" not in parsed.netloc.lower():
        raise ValidationError("GitHub repository URL must be a valid https://github.com/ URL.")
    parts = [p for p in parsed.path.strip("/").split("/") if p]
    if len(parts) < 2:
        raise ValidationError("GitHub repository URL must include owner and repository name.")
    repo_name = parts[1].removesuffix(".git")
    return f"{parts[0]}/{repo_name}"


@transaction.atomic
def schedule_meeting(
    *,
    allocation_id: uuid.UUID,
    actor: CustomUser,
    scheduled_at: datetime,
    agenda: str,
    attendee_ids: list[uuid.UUID] | None = None,
    ip_address: str | None = None,
) -> MeetingLog:
    """Schedules a supervision meeting and notifies team members and supervisor."""
    if not actor.institution_id:
        raise PermissionDenied("Institution context is required.")
    dto = get_allocation_dto(allocation_id=allocation_id, institution_id=actor.institution_id)
    if dto is None:
        raise ValidationError("Project allocation not found in your institution.")
    if not _can_participate_in_project(actor, allocation_id):
        raise PermissionDenied("You are not authorized to schedule meetings for this project.")

    meeting = MeetingLog.objects.create(
        institution_id=actor.institution_id,
        allocation_id=allocation_id,
        created_by=actor,
        scheduled_at=scheduled_at,
        agenda=agenda.strip(),
        status=MeetingLog.Status.SCHEDULED,
    )
    if attendee_ids:
        valid_attendees = CustomUser.objects.filter(
            institution_id=actor.institution_id, id__in=attendee_ids, is_active=True
        )
        meeting.attendees.set(valid_attendees)

    create_audit_log(
        institution=actor.institution,
        actor=actor,
        action="meeting_scheduled",
        target=meeting,
        after={"allocation_id": str(allocation_id), "scheduled_at": scheduled_at.isoformat()},
        ip_address=ip_address,
    )

    members, supervisor = get_allocation_notification_targets(
        allocation_id=allocation_id,
        institution_id=actor.institution_id,
    )
    recipients = list(members)
    if supervisor is not None:
        recipients.append(supervisor)
    send_notification(
        event="meeting_scheduled",
        recipients=recipients,
        title="Supervision Meeting Scheduled",
        message=f"Meeting scheduled for {scheduled_at:%Y-%m-%d %H:%M}: {meeting.agenda}",
        context={"meeting_id": str(meeting.id)},
    )
    return meeting


@transaction.atomic
def record_meeting_notes(
    *,
    meeting_id: uuid.UUID,
    actor: CustomUser,
    notes: str,
    action_items: list[str] | None = None,
    actual_date: datetime | None = None,
    status: str = MeetingLog.Status.COMPLETED,
    attendee_ids: list[uuid.UUID] | None = None,
    ip_address: str | None = None,
) -> MeetingLog:
    """Updates meeting minutes, action items, and completion status."""
    if not actor.institution_id:
        raise PermissionDenied("Institution context is required.")
    meeting = (
        MeetingLog.objects.select_for_update()
        .select_related("institution")
        .filter(id=meeting_id, institution_id=actor.institution_id)
        .first()
    )
    if meeting is None:
        raise ValidationError("Meeting log not found.")
    if not _can_participate_in_project(actor, meeting.allocation_id):
        raise PermissionDenied("You are not authorized to edit this meeting log.")

    meeting.notes = notes.strip()
    if action_items is not None:
        meeting.action_items = [str(item).strip() for item in action_items if str(item).strip()]
    meeting.actual_date = actual_date or timezone.now()
    if status in MeetingLog.Status.values:
        meeting.status = status
    meeting.save()

    if attendee_ids is not None:
        valid_attendees = CustomUser.objects.filter(
            institution_id=actor.institution_id, id__in=attendee_ids, is_active=True
        )
        meeting.attendees.set(valid_attendees)

    create_audit_log(
        institution=meeting.institution,
        actor=actor,
        action="meeting_notes_recorded",
        target=meeting,
        after={"status": meeting.status, "action_item_count": len(meeting.action_items)},
        ip_address=ip_address,
    )
    return meeting


@transaction.atomic
def submit_supervisor_feedback(
    *,
    meeting_id: uuid.UUID,
    supervisor: CustomUser,
    feedback: str,
    ip_address: str | None = None,
) -> MeetingLog:
    """Allows only the assigned supervisor or coordinator/admin to add formal feedback."""
    if not supervisor.institution_id:
        raise PermissionDenied("Institution context is required.")
    meeting = (
        MeetingLog.objects.select_for_update()
        .select_related("institution")
        .filter(id=meeting_id, institution_id=supervisor.institution_id)
        .first()
    )
    if meeting is None:
        raise ValidationError("Meeting log not found.")

    is_privileged = user_has_any_role(
        supervisor, (ROLE_COORDINATOR, ROLE_ADMIN)
    ) or is_user_allocated_supervisor(allocation_id=meeting.allocation_id, user=supervisor)
    if not is_privileged:
        raise PermissionDenied("Only the assigned supervisor or coordinator may submit feedback.")

    meeting.supervisor_feedback = feedback.strip()
    meeting.save(update_fields=["supervisor_feedback", "updated_at"])

    create_audit_log(
        institution=meeting.institution,
        actor=supervisor,
        action="supervisor_feedback_added",
        target=meeting,
        ip_address=ip_address,
    )
    return meeting


@transaction.atomic
def link_repository(
    *,
    allocation_id: uuid.UUID,
    actor: CustomUser,
    provider: str,
    repo_url: str,
    access_token: str = "",
    ip_address: str | None = None,
) -> ProjectRepositoryLink:
    """Associates a Git repository with an allocation and schedules async Celery sync."""
    from apps.supervision.tasks import sync_repository_activity

    if not actor.institution_id:
        raise PermissionDenied("Institution context is required.")
    dto = get_allocation_dto(allocation_id=allocation_id, institution_id=actor.institution_id)
    if dto is None:
        raise ValidationError("Project allocation not found in your institution.")
    if not _can_participate_in_project(actor, allocation_id):
        raise PermissionDenied("You are not authorized to link a repository for this project.")

    if provider == ProjectRepositoryLink.Provider.GITHUB:
        extract_github_repo_slug(repo_url)

    link, _ = ProjectRepositoryLink.objects.update_or_create(
        allocation_id=allocation_id,
        defaults={
            "institution_id": actor.institution_id,
            "provider": provider,
            "repo_url": repo_url.strip(),
            "access_token": access_token.strip(),
            "sync_status": ProjectRepositoryLink.SyncStatus.PENDING,
            "sync_error": "",
        },
    )

    create_audit_log(
        institution=actor.institution,
        actor=actor,
        action="repository_linked",
        target=link,
        after={"provider": link.provider, "repo_url": link.repo_url},
        ip_address=ip_address,
    )

    transaction.on_commit(lambda: sync_repository_activity.delay(str(link.id)))
    return link
