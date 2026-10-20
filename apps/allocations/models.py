"""Models for Team Problem Preferences and Project Allocations."""

from django.conf import settings
from django.core.validators import MinValueValidator
from django.db import models

from apps.common.models import InstitutionScopedModel


class TeamPreference(InstitutionScopedModel):
    """Ordered ranking of a published problem statement submitted by a team leader."""

    team = models.ForeignKey(
        "teams.Team",
        on_delete=models.CASCADE,
        related_name="preferences",
    )
    problem_statement = models.ForeignKey(
        "problems.ProblemStatement",
        on_delete=models.CASCADE,
        related_name="team_preferences",
    )
    rank = models.PositiveIntegerField(validators=[MinValueValidator(1)])
    submitted_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["team", "rank"]
        constraints = [
            models.UniqueConstraint(
                fields=["team", "problem_statement"],
                name="unique_team_problem_preference",
            ),
            models.UniqueConstraint(
                fields=["team", "rank"],
                name="unique_team_preference_rank",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.team} -> #{self.rank} {self.problem_statement}"


class ProjectAllocation(InstitutionScopedModel):
    """Final assignment linking one team, one problem statement, and a supervisor."""

    class Method(models.TextChoices):
        AUTO = "auto", "Algorithmic Allocation"
        MANUAL = "manual", "Manual Override"

    class Status(models.TextChoices):
        ACTIVE = "active", "Active"
        ARCHIVED = "archived", "Archived"

    team = models.OneToOneField(
        "teams.Team",
        on_delete=models.CASCADE,
        related_name="allocation",
    )
    problem_statement = models.ForeignKey(
        "problems.ProblemStatement",
        on_delete=models.CASCADE,
        related_name="allocations",
    )
    supervisor = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="supervised_allocations",
    )
    academic_year = models.CharField(max_length=9)
    allocated_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        related_name="performed_allocations",
    )
    allocation_method = models.CharField(max_length=20, choices=Method.choices, default=Method.AUTO)
    match_score = models.FloatField(default=0.0)
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.ACTIVE)
    notes = models.TextField(blank=True)
    allocated_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-allocated_at"]
        constraints = [
            models.UniqueConstraint(
                fields=["problem_statement"],
                condition=models.Q(status="active"),
                name="unique_active_allocation_per_problem",
            ),
        ]
        indexes = [
            models.Index(fields=["institution", "academic_year", "status"]),
        ]

    def __str__(self) -> str:
        return f"{self.team} -> {self.problem_statement}"
