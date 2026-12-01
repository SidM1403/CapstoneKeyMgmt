"""Business logic for user management, RBAC roles, MFA, and DPDP compliance."""

import base64
import io
import uuid
from dataclasses import dataclass

import qrcode
from django.contrib.auth.models import Group
from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils import timezone
from django_otp.plugins.otp_totp.models import TOTPDevice

from apps.accounts.models import CustomUser
from apps.accounts.roles import CANONICAL_ROLES, ROLE_COORDINATOR, ROLE_SPONSOR, ROLE_SUPERVISOR
from apps.common.models import ConsentRecord, Institution
from apps.common.services import create_audit_log


def ensure_canonical_roles() -> dict[str, Group]:
    """Idempotently creates the 7 canonical institutional Django Groups."""
    groups: dict[str, Group] = {}
    for role_name in CANONICAL_ROLES:
        group, _ = Group.objects.get_or_create(name=role_name)
        groups[role_name] = group
    return groups


@transaction.atomic
def assign_role(
    *,
    user: CustomUser,
    role_name: str,
    actor: CustomUser | None = None,
    ip_address: str | None = None,
) -> CustomUser:
    """Assigns a canonical role group to a user and syncs external sponsor flag."""
    if role_name not in CANONICAL_ROLES:
        raise ValidationError(f"Unknown role: {role_name}")

    group, _ = Group.objects.get_or_create(name=role_name)
    before_roles = user.role_names
    user.groups.add(group)

    if role_name == ROLE_SPONSOR and not user.is_external:
        user.is_external = True
        user.save(update_fields=["is_external"])

    if user.institution_id:
        create_audit_log(
            institution=user.institution,
            actor=actor,
            action="assign_role",
            target=user,
            before={"roles": before_roles},
            after={"roles": user.role_names},
            ip_address=ip_address,
        )
    return user


@transaction.atomic
def create_institution_user(
    *,
    institution: Institution,
    username: str,
    email: str,
    password: str,
    role_name: str,
    first_name: str = "",
    last_name: str = "",
    department: str = "",
    enrollment_number: str = "",
    actor: CustomUser | None = None,
) -> CustomUser:
    """Creates a user scoped to an institution and assigns their initial role."""
    if role_name not in CANONICAL_ROLES:
        raise ValidationError(f"Unknown role: {role_name}")

    user = CustomUser.objects.create_user(
        username=username,
        email=email,
        password=password,
        institution=institution,
        first_name=first_name,
        last_name=last_name,
        department=department,
        enrollment_number=enrollment_number,
        is_external=(role_name == ROLE_SPONSOR),
    )
    assign_role(user=user, role_name=role_name, actor=actor)
    return user


@transaction.atomic
def record_consent(
    *,
    user: CustomUser,
    purpose: str,
    granted: bool,
    ip_address: str | None = None,
) -> ConsentRecord:
    """Records or updates a DPDP Act 2023 user consent choice."""
    if purpose not in ConsentRecord.Purpose.values:
        raise ValidationError(f"Invalid consent purpose: {purpose}")

    now = timezone.now()
    record, _ = ConsentRecord.objects.get_or_create(
        institution=user.institution,
        user=user,
        purpose=purpose,
        defaults={
            "granted": granted,
            "granted_at": now if granted else None,
            "withdrawn_at": None if granted else now,
        },
    )
    before = {"granted": record.granted}
    record.granted = granted
    if granted:
        record.granted_at = now
        record.withdrawn_at = None
    else:
        record.withdrawn_at = now
    record.save(update_fields=["granted", "granted_at", "withdrawn_at", "updated_at"])

    create_audit_log(
        institution=user.institution,
        actor=user,
        action="consent_updated",
        target=record,
        before=before,
        after={"purpose": purpose, "granted": granted},
        ip_address=ip_address,
    )
    return record


def export_user_personal_data(*, user: CustomUser, ip_address: str | None = None) -> dict:
    """DPDP Act 2023 data-subject access export for the authenticated user."""
    consents = [
        {
            "purpose": c.purpose,
            "granted": c.granted,
            "granted_at": c.granted_at.isoformat() if c.granted_at else None,
            "withdrawn_at": c.withdrawn_at.isoformat() if c.withdrawn_at else None,
        }
        for c in ConsentRecord.objects.filter(institution=user.institution, user=user)
    ]

    if user.institution_id:
        create_audit_log(
            institution=user.institution,
            actor=user,
            action="dpdp_data_export",
            target=user,
            ip_address=ip_address,
        )

    return {
        "user_id": str(user.id),
        "institution": user.institution.name if user.institution else None,
        "username": user.username,
        "email": user.email,
        "first_name": user.first_name,
        "last_name": user.last_name,
        "phone": user.phone,
        "department": user.department,
        "enrollment_number": user.enrollment_number,
        "roles": user.role_names,
        "consents": consents,
        "exported_at": timezone.now().isoformat(),
    }


@transaction.atomic
def request_account_anonymization(*, user: CustomUser, ip_address: str | None = None) -> CustomUser:
    """DPDP Act 2023 erasure/anonymization preserving academic & audit integrity."""
    if user.institution_id:
        create_audit_log(
            institution=user.institution,
            actor=user,
            action="dpdp_erasure_request",
            target=user,
            before={"is_anonymized": user.is_anonymized, "is_active": user.is_active},
            after={"is_anonymized": True, "is_active": False},
            ip_address=ip_address,
        )

    user.username = f"anon_{user.id}"
    user.email = ""
    user.first_name = "Anonymized"
    user.last_name = "User"
    user.phone = ""
    user.enrollment_number = ""
    user.is_active = False
    user.is_anonymized = True
    user.set_unusable_password()
    user.save()

    ConsentRecord.objects.filter(user=user, granted=True).update(
        granted=False,
        withdrawn_at=timezone.now(),
    )
    return user


def get_or_create_unconfirmed_totp_device(user: CustomUser) -> tuple[TOTPDevice, str]:
    """Creates or retrieves an unconfirmed TOTP device and returns its QR data URI."""
    device = TOTPDevice.objects.filter(user=user, confirmed=False).first()
    if device is None:
        device = TOTPDevice.objects.create(user=user, name="default", confirmed=False)

    from qrcode.image.svg import SvgPathImage

    img = qrcode.make(device.config_url, image_factory=SvgPathImage)
    buf = io.BytesIO()
    img.save(buf)
    qr_b64 = base64.b64encode(buf.getvalue()).decode("ascii")
    return device, f"data:image/svg+xml;base64,{qr_b64}"


@transaction.atomic
def update_user_profile(
    *,
    user: CustomUser,
    first_name: str,
    last_name: str,
    phone: str,
    department: str,
    expertise_areas: list[str],
    ip_address: str | None = None,
) -> CustomUser:
    """Updates user's non-privileged profile attributes and logs an audit entry."""
    before = {
        "department": user.department,
        "expertise_areas": user.expertise_areas,
    }
    user.first_name = first_name
    user.last_name = last_name
    user.phone = phone
    user.department = department
    user.expertise_areas = expertise_areas
    user.save(update_fields=["first_name", "last_name", "phone", "department", "expertise_areas"])
    if user.institution_id:
        create_audit_log(
            institution=user.institution,
            actor=user,
            action="profile_updated",
            target=user,
            before=before,
            after={"department": department, "expertise_areas": expertise_areas},
            ip_address=ip_address,
        )
    return user


@dataclass(frozen=True)
class SupervisorDTO:
    """Exposed read interface describing an available supervisor and capacity."""

    id: uuid.UUID
    username: str
    full_name: str
    department: str
    expertise_areas: tuple[str, ...]
    max_supervision_slots: int


def get_supervisor_dtos(
    *, institution_id: uuid.UUID, lock_rows: bool = False
) -> list[SupervisorDTO]:
    """Returns active supervisors scoped to an institution, optionally locked for update."""
    # Subquery avoids DISTINCT + FOR UPDATE, which PostgreSQL rejects with NotSupportedError.
    supervisor_ids = CustomUser.objects.filter(
        institution_id=institution_id,
        is_active=True,
        groups__name=ROLE_SUPERVISOR,
    ).values_list("id", flat=True)
    qs = CustomUser.objects.filter(id__in=supervisor_ids)
    qs = qs.order_by("id").select_for_update() if lock_rows else qs.order_by("username")
    return [
        SupervisorDTO(
            id=sup.id,
            username=sup.username,
            full_name=sup.get_full_name() or sup.username,
            department=sup.department,
            expertise_areas=tuple(sup.expertise_areas or []),
            max_supervision_slots=sup.max_supervision_slots,
        )
        for sup in qs
    ]


def get_user_in_institution(*, user_id: uuid.UUID, institution_id: uuid.UUID) -> CustomUser | None:
    """Fetches an active user scoped cleanly to an institution."""
    return CustomUser.objects.filter(
        id=user_id, institution_id=institution_id, is_active=True
    ).first()


def get_users_by_role(*, institution_id: uuid.UUID, role_name: str) -> list[CustomUser]:
    """Returns active users holding a specific canonical role within an institution."""
    return list(
        CustomUser.objects.filter(
            institution_id=institution_id,
            is_active=True,
            groups__name=role_name,
        )
        .distinct()
        .order_by("username")
    )


def get_institution_coordinators(*, institution_id: uuid.UUID) -> list[CustomUser]:
    """Returns active coordinators within an institution for governance notifications."""
    return get_users_by_role(institution_id=institution_id, role_name=ROLE_COORDINATOR)
