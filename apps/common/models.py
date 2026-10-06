"""Core multi-tenant, audit logging, consent, and notification models."""

import uuid

from django.conf import settings
from django.core.exceptions import PermissionDenied, ValidationError
from django.db import models


class TimestampedModel(models.Model):
    """Abstract base model with UUID primary key and UTC timestamps."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        abstract = True


class Institution(TimestampedModel):
    """Tenant entity representing a university or academic institution."""

    name = models.CharField(max_length=255)
    slug = models.SlugField(max_length=100, unique=True)
    domain = models.CharField(max_length=255, unique=True, null=True, blank=True)
    data_retention_years = models.PositiveIntegerField(default=7)
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ["name"]

    def __str__(self) -> str:
        return self.name


class InstitutionScopedQuerySet(models.QuerySet):
    """QuerySet helper enforcing institution scoping."""

    def for_institution(self, institution: Institution | uuid.UUID | None):
        if institution is None:
            return self.none()
        inst_id = institution.id if isinstance(institution, Institution) else institution
        return self.filter(institution_id=inst_id)


class InstitutionScopedManager(models.Manager):
    """Default manager exposing institution-scoped filtering."""

    def get_queryset(self) -> InstitutionScopedQuerySet:
        return InstitutionScopedQuerySet(self.model, using=self._db)

    def for_institution(self, institution: Institution | uuid.UUID | None):
        return self.get_queryset().for_institution(institution)


class InstitutionScopedModel(TimestampedModel):
    """Abstract multi-tenant base model scoped to an Institution."""

    institution = models.ForeignKey(
        "common.Institution",
        on_delete=models.CASCADE,
        related_name="%(app_label)s_%(class)s_set",
    )

    objects = InstitutionScopedManager()

    class Meta:
        abstract = True


class AuditLogQuerySet(models.QuerySet):
    """Blocks bulk updates and deletes on immutable AuditLog rows."""

    def update(self, **kwargs):
        raise PermissionDenied("AuditLog entries are immutable and cannot be updated.")

    def delete(self):
        raise PermissionDenied("AuditLog entries are immutable and cannot be deleted.")


class AuditLogManager(models.Manager):
    """Manager using AuditLogQuerySet to enforce immutability."""

    def get_queryset(self) -> AuditLogQuerySet:
        return AuditLogQuerySet(self.model, using=self._db)


class AuditLog(models.Model):
    """Immutable audit log for every privileged action across the platform."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    institution = models.ForeignKey(
        "common.Institution",
        on_delete=models.CASCADE,
        related_name="audit_logs",
    )
    actor = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="audit_logs",
    )
    actor_label = models.CharField(max_length=255, blank=True)
    action = models.CharField(max_length=100)
    target_type = models.CharField(max_length=100)
    target_id = models.UUIDField(null=True, blank=True)
    before = models.JSONField(null=True, blank=True)
    after = models.JSONField(null=True, blank=True)
    ip_address = models.GenericIPAddressField(null=True, blank=True)
    timestamp = models.DateTimeField(auto_now_add=True)

    objects = AuditLogManager()

    class Meta:
        ordering = ["-timestamp"]
        indexes = [
            models.Index(fields=["institution", "-timestamp"]),
            models.Index(fields=["actor", "-timestamp"]),
            models.Index(fields=["target_type", "target_id"]),
        ]

    def __str__(self) -> str:
        return f"{self.action} on {self.target_type} ({self.timestamp})"

    def save(self, *args, **kwargs):
        if not self._state.adding:
            raise ValidationError("AuditLog entries are immutable and cannot be modified.")
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise PermissionDenied("AuditLog entries are immutable and cannot be deleted.")


class ConsentRecord(InstitutionScopedModel):
    """DPDP Act 2023 purpose-limitation consent record."""

    class Purpose(models.TextChoices):
        ACADEMIC_MANAGEMENT = "academic_management", "Academic Project Management"
        SIMILARITY_CHECKING = "similarity_checking", "Originality & Similarity Checking"
        PUBLIC_SHOWCASE = "public_showcase", "Public Project Showcase"
        SPONSOR_COMMUNICATION = "sponsor_communication", "External Sponsor Communication"

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="consent_records",
    )
    purpose = models.CharField(max_length=50, choices=Purpose.choices)
    granted = models.BooleanField(default=False)
    granted_at = models.DateTimeField(null=True, blank=True)
    withdrawn_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["institution", "user", "purpose"],
                name="unique_consent_per_user_purpose",
            ),
        ]

    def __str__(self) -> str:
        state = "granted" if self.granted else "withdrawn"
        return f"{self.user_id} - {self.purpose} ({state})"


class Notification(InstitutionScopedModel):
    """In-app notification record dispatched by domain services."""

    recipient = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="notifications",
    )
    event = models.CharField(max_length=100)
    title = models.CharField(max_length=255)
    message = models.TextField()
    context = models.JSONField(default=dict, blank=True)
    is_read = models.BooleanField(default=False)
    read_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["recipient", "is_read", "-created_at"]),
        ]

    def __str__(self) -> str:
        return f"[{self.event}] {self.title}"
