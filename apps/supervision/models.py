"""Models for Supervision Meeting Logs and Project Git Repository Links."""

from django.conf import settings
from django.db import models

from apps.common.fields import EncryptedCharField
from apps.common.models import InstitutionScopedModel


class MeetingLog(InstitutionScopedModel):
    """Scheduled or completed supervision meeting with notes and action items."""

    class Status(models.TextChoices):
        SCHEDULED = "scheduled", "Scheduled"
        COMPLETED = "completed", "Completed"
        CANCELLED = "cancelled", "Cancelled"
        NO_SHOW = "no_show", "No Show"

    allocation = models.ForeignKey(
        "allocations.ProjectAllocation",
        on_delete=models.CASCADE,
        related_name="meeting_logs",
    )
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="created_meeting_logs",
    )
    scheduled_at = models.DateTimeField()
    actual_date = models.DateTimeField(null=True, blank=True)
    attendees = models.ManyToManyField(
        settings.AUTH_USER_MODEL,
        related_name="attended_meeting_logs",
        blank=True,
    )
    agenda = models.TextField()
    notes = models.TextField(blank=True)
    supervisor_feedback = models.TextField(blank=True)
    action_items = models.JSONField(default=list, blank=True)
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.SCHEDULED)

    class Meta:
        ordering = ["-scheduled_at"]

    def __str__(self) -> str:
        return f"Meeting ({self.allocation.team.name}) @ {self.scheduled_at:%Y-%m-%d}"


class ProjectRepositoryLink(InstitutionScopedModel):
    """Links a project allocation to its GitHub/GitLab repository for async sync."""

    class Provider(models.TextChoices):
        GITHUB = "github", "GitHub"
        GITLAB = "gitlab", "GitLab"

    class SyncStatus(models.TextChoices):
        PENDING = "pending", "Pending Sync"
        SYNCED = "synced", "Synced"
        ERROR = "error", "Sync Error"

    allocation = models.OneToOneField(
        "allocations.ProjectAllocation",
        on_delete=models.CASCADE,
        related_name="repository_link",
    )
    provider = models.CharField(max_length=20, choices=Provider.choices, default=Provider.GITHUB)
    repo_url = models.URLField(max_length=500)
    access_token = EncryptedCharField(max_length=500, blank=True)
    sync_status = models.CharField(
        max_length=20, choices=SyncStatus.choices, default=SyncStatus.PENDING
    )
    sync_error = models.TextField(blank=True)
    last_synced_at = models.DateTimeField(null=True, blank=True)
    commit_summary = models.JSONField(default=dict, blank=True)

    def __str__(self) -> str:
        return f"{self.provider}: {self.repo_url}"
