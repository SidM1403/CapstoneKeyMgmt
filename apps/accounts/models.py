"""CustomUser model scoped to Institution with role and capacity metadata."""

import uuid

from django.contrib.auth.models import AbstractUser, UserManager
from django.db import models

from apps.accounts.roles import ROLE_SPONSOR


class CustomUserManager(UserManager):
    """User manager ensuring superuser creation works cleanly with institutions."""

    def create_superuser(self, username, email=None, password=None, **extra_fields):
        if "institution" not in extra_fields and "institution_id" not in extra_fields:
            from apps.common.models import Institution

            inst, _ = Institution.objects.get_or_create(
                slug="default-university",
                defaults={"name": "Default University", "domain": "localhost"},
            )
            extra_fields["institution"] = inst
        return super().create_superuser(username, email=email, password=password, **extra_fields)


class CustomUser(AbstractUser):
    """Multi-tenant user account supporting all 7 institutional roles."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    institution = models.ForeignKey(
        "common.Institution",
        on_delete=models.CASCADE,
        related_name="users",
        null=True,
        blank=True,
    )
    phone = models.CharField(max_length=20, blank=True)
    department = models.CharField(max_length=100, blank=True)
    enrollment_number = models.CharField(max_length=50, blank=True)
    expertise_areas = models.JSONField(default=list, blank=True)
    max_supervision_slots = models.PositiveIntegerField(default=5)
    is_external = models.BooleanField(default=False)
    is_anonymized = models.BooleanField(default=False)

    objects = CustomUserManager()

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["institution", "email"],
                condition=~models.Q(email=""),
                name="unique_email_per_institution",
            ),
        ]

    @property
    def role_names(self) -> list[str]:
        return list(self.groups.values_list("name", flat=True))

    def has_role(self, role_name: str) -> bool:
        return self.groups.filter(name=role_name).exists()

    @property
    def is_sponsor(self) -> bool:
        return self.is_external or self.has_role(ROLE_SPONSOR)
