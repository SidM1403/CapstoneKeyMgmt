"""Models for Automated Originality and Code Similarity Checking."""

from decimal import Decimal

from django.conf import settings
from django.db import models

from apps.common.models import InstitutionScopedModel


def similarity_report_upload_path(instance: "SimilarityReport", filename: str) -> str:
    safe_name = filename.replace("\\", "/").split("/")[-1]
    return f"institutions/{instance.institution_id}/similarity_reports/{instance.id}_{safe_name}"


class SimilarityReport(InstitutionScopedModel):
    """Stores automated and reviewed plagiarism/code-similarity check outcomes."""

    class ToolUsed(models.TextChoices):
        JPLAG = "jplag", "JPlag"
        MOSS = "moss", "MOSS"
        BUILTIN_TEXT = "builtin_text", "Built-in Text Analyzer"
        BUILTIN_CODE = "builtin_code", "Built-in Code Analyzer"
        MANUAL = "manual", "Manual"

    class Status(models.TextChoices):
        QUEUED = "queued", "Queued"
        RUNNING = "running", "Running"
        COMPLETED = "completed", "Completed"
        FAILED = "failed", "Failed"

    class ReviewStatus(models.TextChoices):
        PENDING = "pending", "Pending Review"
        CLEARED = "cleared", "Cleared"
        CONFIRMED_PLAGIARISM = "confirmed_plagiarism", "Confirmed Plagiarism"

    deliverable_version = models.ForeignKey(
        "milestones.DeliverableVersion",
        on_delete=models.CASCADE,
        related_name="similarity_reports",
    )
    tool_used = models.CharField(
        max_length=30, choices=ToolUsed.choices, default=ToolUsed.BUILTIN_TEXT
    )
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.QUEUED)
    similarity_score = models.DecimalField(max_digits=5, decimal_places=2, null=True, blank=True)
    threshold_used = models.DecimalField(max_digits=5, decimal_places=2, default=Decimal("25.00"))
    matched_sources = models.JSONField(default=list, blank=True)
    report_file = models.FileField(
        upload_to=similarity_report_upload_path, max_length=500, blank=True
    )
    is_flagged = models.BooleanField(default=False)
    error_message = models.TextField(blank=True)
    checked_at = models.DateTimeField(null=True, blank=True)
    reviewed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="reviewed_similarity_reports",
    )
    review_status = models.CharField(
        max_length=30, choices=ReviewStatus.choices, default=ReviewStatus.PENDING
    )
    review_notes = models.TextField(blank=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["institution", "status", "is_flagged"]),
            models.Index(fields=["institution", "review_status"]),
        ]

    def __str__(self) -> str:
        return f"Similarity {self.deliverable_version_id} [{self.status}]"
