"""Domain models for Milestone Templates, Project Milestones, and Immutable Deliverables."""

from django.conf import settings
from django.core.exceptions import PermissionDenied, ValidationError
from django.db import models

from apps.common.models import InstitutionScopedModel


def deliverable_upload_path(instance: "DeliverableVersion", filename: str) -> str:
    """Deterministic tenant-isolated S3 object key for deliverable artifacts."""
    safe_name = filename.replace("\\", "/").split("/")[-1]
    return (
        f"institutions/{instance.institution_id}/deliverables/"
        f"{instance.deliverable_id}/v{instance.version_number}_{safe_name}"
    )


class MilestoneTemplate(InstitutionScopedModel):
    """Reusable programme-level schedule template of milestones and expected deliverables."""

    name = models.CharField(max_length=200)
    programme = models.CharField(max_length=100)
    milestones_json = models.JSONField(default=list, blank=True)
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ["programme", "name"]
        constraints = [
            models.UniqueConstraint(
                fields=["institution", "programme", "name"],
                name="unique_milestone_template_per_programme",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.programme}: {self.name}"


class Milestone(InstitutionScopedModel):
    """Scheduled project checkpoint linked to an active ProjectAllocation."""

    class Status(models.TextChoices):
        PENDING = "pending", "Pending"
        SUBMITTED = "submitted", "Submitted"
        APPROVED = "approved", "Approved"
        OVERDUE = "overdue", "Overdue"

    allocation = models.ForeignKey(
        "allocations.ProjectAllocation",
        on_delete=models.CASCADE,
        related_name="milestones",
    )
    title = models.CharField(max_length=200)
    description = models.TextField(blank=True)
    due_date = models.DateField()
    completed_at = models.DateTimeField(null=True, blank=True)
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.PENDING)

    class Meta:
        ordering = ["due_date", "created_at"]
        indexes = [
            models.Index(fields=["institution", "status", "due_date"]),
        ]

    def __str__(self) -> str:
        return f"{self.title} ({self.status})"


class Deliverable(InstitutionScopedModel):
    """Required submission slot belonging to a Milestone."""

    class DeliverableType(models.TextChoices):
        DOCUMENT = "document", "Document"
        CODE = "code", "Code Archive"
        PRESENTATION = "presentation", "Presentation"
        DATASET = "dataset", "Dataset"
        OTHER = "other", "Other"

    milestone = models.ForeignKey(
        Milestone,
        on_delete=models.CASCADE,
        related_name="deliverables",
    )
    title = models.CharField(max_length=200)
    description = models.TextField(blank=True)
    deliverable_type = models.CharField(
        max_length=20,
        choices=DeliverableType.choices,
        default=DeliverableType.DOCUMENT,
    )

    class Meta:
        ordering = ["created_at"]

    def __str__(self) -> str:
        return f"{self.milestone.title} — {self.title}"


class DeliverableVersion(InstitutionScopedModel):
    """Append-only, immutable student submission artifact version."""

    deliverable = models.ForeignKey(
        Deliverable,
        on_delete=models.CASCADE,
        related_name="versions",
    )
    submitted_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="submitted_deliverable_versions",
    )
    file = models.FileField(upload_to=deliverable_upload_path, max_length=500)
    original_filename = models.CharField(max_length=255)
    file_size = models.PositiveBigIntegerField()
    mime_type = models.CharField(max_length=150)
    version_number = models.PositiveIntegerField()
    submitted_at = models.DateTimeField(auto_now_add=True)
    checksum = models.CharField(max_length=64)

    class Meta:
        ordering = ["-version_number"]
        constraints = [
            models.UniqueConstraint(
                fields=["deliverable", "version_number"],
                name="unique_deliverable_version",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.deliverable.title} v{self.version_number}"

    def save(self, *args, **kwargs):
        if not self._state.adding:
            raise ValidationError("DeliverableVersion records are immutable and cannot be edited.")
        super().save(*args, **kwargs)

    def delete(self, using=None, keep_parents=False, *, allow_retention_purge: bool = False):
        if not allow_retention_purge:
            raise PermissionDenied(
                "DeliverableVersion records are immutable and cannot be deleted."
            )
        return super().delete(using=using, keep_parents=keep_parents)
