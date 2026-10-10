"""Models for the Problem Statement Marketplace."""

from django.conf import settings
from django.core.validators import MinValueValidator
from django.db import models

from apps.common.models import InstitutionScopedModel


class ProblemStatement(InstitutionScopedModel):
    """A capstone problem statement proposed by faculty or verified sponsors."""

    class Status(models.TextChoices):
        DRAFT = "draft", "Draft"
        SUBMITTED = "submitted", "Submitted for Review"
        APPROVED = "approved", "Approved"
        PUBLISHED = "published", "Published"
        ALLOCATED = "allocated", "Allocated"
        ARCHIVED = "archived", "Archived"

    title = models.CharField(max_length=300)
    description = models.TextField()
    submitted_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="submitted_problems",
    )
    sponsor = models.ForeignKey(
        "sponsors.Sponsor",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="problem_statements",
    )
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.DRAFT)
    department = models.CharField(max_length=100)
    tags = models.JSONField(default=list, blank=True)
    required_skills = models.JSONField(default=list, blank=True)
    min_team_size = models.PositiveIntegerField(default=2, validators=[MinValueValidator(1)])
    max_team_size = models.PositiveIntegerField(default=5, validators=[MinValueValidator(1)])
    academic_year = models.CharField(max_length=9)
    is_sponsored = models.BooleanField(default=False)
    published_at = models.DateTimeField(null=True, blank=True)
    curator_notes = models.TextField(blank=True)

    class Meta:
        ordering = ["-published_at", "-created_at"]
        indexes = [
            models.Index(fields=["institution", "status", "department"]),
            models.Index(fields=["institution", "academic_year", "is_sponsored"]),
        ]

    def __str__(self) -> str:
        return self.title
