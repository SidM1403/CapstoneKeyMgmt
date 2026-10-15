"""Models for Team Formation and Invitations."""

from django.conf import settings
from django.db import models

from apps.common.models import InstitutionScopedModel


class Team(InstitutionScopedModel):
    """Student capstone team scoped to an institution and academic year."""

    class Status(models.TextChoices):
        FORMING = "forming", "Forming"
        LOCKED = "locked", "Locked"
        DISBANDED = "disbanded", "Disbanded"

    name = models.CharField(max_length=150)
    academic_year = models.CharField(max_length=9)
    leader = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="led_teams",
    )
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.FORMING)
    is_cross_department = models.BooleanField(default=False)
    locked_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at"]
        constraints = [
            models.UniqueConstraint(
                fields=["institution", "academic_year", "name"],
                condition=~models.Q(status="disbanded"),
                name="unique_active_team_name_per_year",
            ),
        ]
        indexes = [
            models.Index(fields=["institution", "academic_year", "status"]),
        ]

    def __str__(self) -> str:
        return f"{self.name} ({self.academic_year})"


class TeamMember(InstitutionScopedModel):
    """Membership binding a student to at most one active team per academic year."""

    class RoleInTeam(models.TextChoices):
        LEADER = "leader", "Leader"
        MEMBER = "member", "Member"

    team = models.ForeignKey(Team, on_delete=models.CASCADE, related_name="memberships")
    student = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="team_memberships",
    )
    role_in_team = models.CharField(
        max_length=20, choices=RoleInTeam.choices, default=RoleInTeam.MEMBER
    )
    academic_year = models.CharField(max_length=9)
    is_active = models.BooleanField(default=True)
    joined_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["joined_at"]
        constraints = [
            models.UniqueConstraint(
                fields=["institution", "student", "academic_year"],
                condition=models.Q(is_active=True),
                name="unique_active_student_team_per_year",
            ),
            models.UniqueConstraint(
                fields=["team", "student"],
                condition=models.Q(is_active=True),
                name="unique_active_student_per_team",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.student} -> {self.team} ({self.role_in_team})"


class TeamInvitation(InstitutionScopedModel):
    """Invitation extended by a team leader to another student."""

    class Status(models.TextChoices):
        PENDING = "pending", "Pending"
        ACCEPTED = "accepted", "Accepted"
        DECLINED = "declined", "Declined"
        EXPIRED = "expired", "Expired"

    team = models.ForeignKey(Team, on_delete=models.CASCADE, related_name="invitations")
    invited_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="sent_team_invitations",
    )
    invitee = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="received_team_invitations",
    )
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.PENDING)
    responded_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at"]
        constraints = [
            models.UniqueConstraint(
                fields=["team", "invitee"],
                condition=models.Q(status="pending"),
                name="unique_pending_invite_per_team_invitee",
            ),
        ]

    def __str__(self) -> str:
        return f"Invite {self.invitee} -> {self.team} [{self.status}]"
