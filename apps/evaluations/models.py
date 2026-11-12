"""Models for Multi-Examiner Evaluation, Viva Scheduling, and Divergence Moderation."""

from decimal import Decimal

from django.conf import settings
from django.db import models

from apps.common.models import InstitutionScopedModel


class Rubric(InstitutionScopedModel):
    """Programme-specific assessment rubric with configurable divergence threshold."""

    name = models.CharField(max_length=150)
    programme = models.CharField(max_length=120)
    criteria = models.JSONField(default=list)
    total_max_score = models.DecimalField(max_digits=6, decimal_places=2, default=Decimal("100.00"))
    divergence_threshold_pct = models.DecimalField(
        max_digits=5,
        decimal_places=2,
        default=Decimal("15.00"),
    )
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ["programme", "name"]
        indexes = [
            models.Index(fields=["institution", "programme", "is_active"]),
        ]

    def __str__(self) -> str:
        return f"{self.name} ({self.programme})"


class VivaSchedule(InstitutionScopedModel):
    """Scheduled Viva Voce examination session with assigned examiners."""

    class Status(models.TextChoices):
        SCHEDULED = "scheduled", "Scheduled"
        COMPLETED = "completed", "Completed"
        RESCHEDULED = "rescheduled", "Rescheduled"

    allocation = models.ForeignKey(
        "allocations.ProjectAllocation",
        on_delete=models.CASCADE,
        related_name="viva_schedules",
    )
    scheduled_at = models.DateTimeField()
    venue = models.CharField(max_length=255)
    examiners = models.ManyToManyField(
        settings.AUTH_USER_MODEL,
        related_name="assigned_vivas",
        blank=True,
    )
    status = models.CharField(
        max_length=20,
        choices=Status.choices,
        default=Status.SCHEDULED,
    )
    notes = models.TextField(blank=True)

    class Meta:
        ordering = ["scheduled_at"]
        indexes = [
            models.Index(fields=["institution", "allocation", "scheduled_at"]),
        ]

    def __str__(self) -> str:
        return f"Viva {self.allocation_id} @ {self.scheduled_at:%Y-%m-%d %H:%M}"


class Evaluation(InstitutionScopedModel):
    """Individual examiner evaluation scores locked once marked final."""

    allocation = models.ForeignKey(
        "allocations.ProjectAllocation",
        on_delete=models.CASCADE,
        related_name="evaluations",
    )
    examiner = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="submitted_evaluations",
    )
    rubric = models.ForeignKey(
        Rubric,
        on_delete=models.PROTECT,
        related_name="evaluations",
    )
    scores = models.JSONField(default=dict)
    total_score = models.DecimalField(max_digits=6, decimal_places=2, default=Decimal("0.00"))
    comments = models.TextField(blank=True)
    evaluated_at = models.DateTimeField(auto_now_add=True)
    is_final = models.BooleanField(default=True)

    class Meta:
        ordering = ["-evaluated_at"]
        constraints = [
            models.UniqueConstraint(
                fields=["allocation", "examiner", "rubric"],
                name="unique_examiner_evaluation",
            ),
        ]
        indexes = [
            models.Index(fields=["institution", "allocation", "rubric", "is_final"]),
        ]

    def __str__(self) -> str:
        return f"Eval {self.allocation_id} by {self.examiner_id}: {self.total_score}"


class Moderation(InstitutionScopedModel):
    """Triggered automatically when multi-examiner final scores diverge beyond threshold."""

    class Status(models.TextChoices):
        PENDING = "pending", "Pending Moderation"
        IN_REVIEW = "in_review", "In Review"
        RESOLVED = "resolved", "Resolved"

    allocation = models.ForeignKey(
        "allocations.ProjectAllocation",
        on_delete=models.CASCADE,
        related_name="moderations",
    )
    rubric = models.ForeignKey(
        Rubric,
        on_delete=models.PROTECT,
        related_name="moderations",
    )
    triggered_by_rule = models.CharField(max_length=120, default="examiner_divergence")
    divergence_percentage = models.DecimalField(max_digits=5, decimal_places=2)
    moderator = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="moderated_evaluations",
    )
    moderated_score = models.DecimalField(max_digits=6, decimal_places=2, null=True, blank=True)
    resolution = models.TextField(blank=True)
    resolved_at = models.DateTimeField(null=True, blank=True)
    status = models.CharField(
        max_length=20,
        choices=Status.choices,
        default=Status.PENDING,
    )

    class Meta:
        ordering = ["-created_at"]
        constraints = [
            models.UniqueConstraint(
                fields=["allocation", "rubric"],
                name="unique_moderation_per_allocation_rubric",
            ),
        ]
        indexes = [
            models.Index(fields=["institution", "status"]),
        ]

    def __str__(self) -> str:
        return f"Moderation {self.allocation_id} ({self.divergence_percentage}%)"
