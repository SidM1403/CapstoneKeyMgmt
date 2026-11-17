"""Models for Institutional Project Archive & Public Showcase Permissions."""

from django.conf import settings
from django.db import models

from apps.common.models import InstitutionScopedModel


def archive_report_upload_path(instance: "ArchiveEntry", filename: str) -> str:
    safe_name = filename.replace("\\", "/").split("/")[-1]
    return f"institutions/{instance.institution_id}/archive/{instance.id}_{safe_name}"


class ArchiveEntry(InstitutionScopedModel):
    """Archived capstone project record with outcome tracking and searchable metadata."""

    allocation = models.OneToOneField(
        "allocations.ProjectAllocation",
        on_delete=models.CASCADE,
        related_name="archive_entry",
    )
    abstract = models.TextField()
    keywords = models.JSONField(default=list, blank=True)
    final_report = models.FileField(
        upload_to=archive_report_upload_path,
        max_length=500,
        blank=True,
    )
    repository_url = models.URLField(blank=True)
    outcomes = models.JSONField(default=list, blank=True)
    search_blob = models.TextField(blank=True, editable=False)
    archived_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-archived_at"]
        indexes = [
            models.Index(fields=["institution", "archived_at"]),
        ]

    def __str__(self) -> str:
        return f"Archive {self.allocation_id}"


class ShowcasePermission(InstitutionScopedModel):
    """Per-project public publication and field-level redaction policy."""

    archive_entry = models.OneToOneField(
        ArchiveEntry,
        on_delete=models.CASCADE,
        related_name="showcase_permission",
    )
    is_public = models.BooleanField(default=False)
    approved_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="approved_showcases",
    )
    approved_at = models.DateTimeField(null=True, blank=True)
    restricted_fields = models.JSONField(default=list, blank=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["institution", "is_public"]),
        ]

    def __str__(self) -> str:
        return f"Showcase {self.archive_entry_id} (public={self.is_public})"
