"""Models for external sponsor onboarding, agreements, and payment milestones."""

from decimal import Decimal

from django.conf import settings
from django.core.validators import MinValueValidator
from django.db import models

from apps.common.fields import EncryptedCharField, EncryptedTextField
from apps.common.models import InstitutionScopedModel


class Sponsor(InstitutionScopedModel):
    """External industry sponsor scoped to an institution."""

    company_name = models.CharField(max_length=200)
    contact_person = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="sponsor_profiles",
    )
    website = models.URLField(blank=True)
    industry = models.CharField(max_length=100)
    tax_or_registration_id = EncryptedCharField(max_length=500, blank=True)
    is_verified = models.BooleanField(default=False)
    verified_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="verified_sponsors",
    )
    verified_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["company_name"]
        constraints = [
            models.UniqueConstraint(
                fields=["institution", "contact_person"],
                name="unique_sponsor_per_contact_institution",
            ),
        ]

    def __str__(self) -> str:
        return self.company_name


class SponsorshipAgreement(InstitutionScopedModel):
    """IP schedule and financial agreement linking a sponsor to a problem statement."""

    class Status(models.TextChoices):
        DRAFT = "draft", "Draft"
        ACTIVE = "active", "Active"
        COMPLETED = "completed", "Completed"
        TERMINATED = "terminated", "Terminated"

    sponsor = models.ForeignKey(
        Sponsor,
        on_delete=models.CASCADE,
        related_name="agreements",
    )
    problem_statement = models.ForeignKey(
        "problems.ProblemStatement",
        on_delete=models.CASCADE,
        related_name="sponsorship_agreements",
    )
    ip_terms = models.TextField()
    total_amount = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        validators=[MinValueValidator(Decimal("0.00"))],
    )
    agreement_document = models.FileField(upload_to="agreements/", blank=True)
    signed_at = models.DateTimeField(null=True, blank=True)
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.DRAFT)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self) -> str:
        return f"Agreement: {self.sponsor.company_name} -> {self.problem_statement_id}"


class PaymentMilestone(InstitutionScopedModel):
    """Individual payment milestone scheduled under a SponsorshipAgreement."""

    agreement = models.ForeignKey(
        SponsorshipAgreement,
        on_delete=models.CASCADE,
        related_name="payment_milestones",
    )
    title = models.CharField(max_length=200)
    amount = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        validators=[MinValueValidator(Decimal("0.01"))],
    )
    due_date = models.DateField()
    paid_at = models.DateTimeField(null=True, blank=True)
    reference_note = EncryptedTextField(blank=True)

    class Meta:
        ordering = ["due_date"]

    def __str__(self) -> str:
        return f"{self.title} ({self.amount})"

    @property
    def is_paid(self) -> bool:
        return self.paid_at is not None
