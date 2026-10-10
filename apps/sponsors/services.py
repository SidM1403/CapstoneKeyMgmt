"""Business logic and exposed cross-app interfaces for sponsor management."""

import uuid
from dataclasses import dataclass
from datetime import date
from decimal import Decimal

from django.core.exceptions import PermissionDenied, ValidationError
from django.db import transaction
from django.db.models import Sum
from django.utils import timezone

from apps.accounts.roles import ROLE_ADMIN, ROLE_COORDINATOR, ROLE_SPONSOR
from apps.accounts.services import assign_role
from apps.common.models import Institution
from apps.common.permissions import user_has_any_role
from apps.common.services import create_audit_log, send_notification
from apps.common.storage import validate_uploaded_file
from apps.sponsors.models import PaymentMilestone, Sponsor, SponsorshipAgreement

AGREEMENT_ALLOWED_MIMES = ("application/pdf",)
AGREEMENT_MAX_BYTES = 10 * 1024 * 1024  # 10 MB


@dataclass(frozen=True)
class SponsorDTO:
    id: uuid.UUID
    company_name: str
    is_verified: bool
    institution_id: uuid.UUID


def get_sponsor_for_user(user) -> SponsorDTO | None:
    """Exposed cross-app read interface returning sponsor DTO for a contact user."""
    if not user or not getattr(user, "institution_id", None):
        return None
    sponsor = (
        Sponsor.objects.for_institution(user.institution_id).filter(contact_person=user).first()
    )
    if sponsor is None:
        return None
    return SponsorDTO(
        id=sponsor.id,
        company_name=sponsor.company_name,
        is_verified=sponsor.is_verified,
        institution_id=sponsor.institution_id,
    )


def is_sponsor_verified(sponsor_id: uuid.UUID | None) -> bool:
    """Exposed cross-app check verifying whether a sponsor has been verified."""
    if sponsor_id is None:
        return False
    return Sponsor.objects.filter(id=sponsor_id, is_verified=True).exists()


@transaction.atomic
def onboard_sponsor(
    *,
    user,
    institution: Institution,
    company_name: str,
    industry: str,
    website: str = "",
    tax_or_registration_id: str = "",
    ip_address: str | None = None,
) -> Sponsor:
    """Creates or updates an external sponsor profile for the contact user."""
    if not user.has_role(ROLE_SPONSOR):
        assign_role(user=user, role_name=ROLE_SPONSOR, actor=user, ip_address=ip_address)

    sponsor, created = Sponsor.objects.get_or_create(
        institution=institution,
        contact_person=user,
        defaults={
            "company_name": company_name,
            "industry": industry,
            "website": website,
            "tax_or_registration_id": tax_or_registration_id,
        },
    )
    if not created:
        sponsor.company_name = company_name
        sponsor.industry = industry
        sponsor.website = website
        if tax_or_registration_id:
            sponsor.tax_or_registration_id = tax_or_registration_id
        sponsor.save()

    create_audit_log(
        institution=institution,
        actor=user,
        action="sponsor_onboarded" if created else "sponsor_updated",
        target=sponsor,
        after={"company_name": company_name, "industry": industry},
        ip_address=ip_address,
    )
    return sponsor


@transaction.atomic
def verify_sponsor(
    *,
    sponsor_id: uuid.UUID,
    actor,
    approve: bool = True,
    ip_address: str | None = None,
) -> Sponsor:
    """Coordinator/Admin verifies or revokes verification for a sponsor."""
    if not user_has_any_role(actor, (ROLE_COORDINATOR, ROLE_ADMIN)):
        raise PermissionDenied("Only Project Coordinators or Administrators can verify sponsors.")

    sponsor = Sponsor.objects.select_for_update().get(id=sponsor_id, institution=actor.institution)
    before = {"is_verified": sponsor.is_verified}
    sponsor.is_verified = approve
    sponsor.verified_by = actor if approve else None
    sponsor.verified_at = timezone.now() if approve else None
    sponsor.save(update_fields=["is_verified", "verified_by", "verified_at", "updated_at"])

    create_audit_log(
        institution=sponsor.institution,
        actor=actor,
        action="sponsor_verified" if approve else "sponsor_unverified",
        target=sponsor,
        before=before,
        after={"is_verified": sponsor.is_verified},
        ip_address=ip_address,
    )
    send_notification(
        event="sponsor_verification_updated",
        recipients=[sponsor.contact_person],
        title=f"Sponsor verification {'approved' if approve else 'revoked'}",
        message=f"Your sponsor profile for {sponsor.company_name} status was updated.",
        context={"sponsor_id": str(sponsor.id), "is_verified": approve},
    )
    return sponsor


@transaction.atomic
def create_sponsorship_agreement(
    *,
    sponsor: Sponsor,
    problem_statement_id: uuid.UUID,
    ip_terms: str,
    total_amount: Decimal,
    actor,
    agreement_document=None,
    status: str = SponsorshipAgreement.Status.DRAFT,
    ip_address: str | None = None,
) -> SponsorshipAgreement:
    """Creates a sponsorship agreement validating ownership, decimal money, and PDF upload."""
    from apps.problems.services import get_problem_summary

    is_manager = user_has_any_role(actor, (ROLE_COORDINATOR, ROLE_ADMIN))
    if not is_manager and sponsor.contact_person_id != actor.id:
        raise PermissionDenied("You cannot create an agreement for another sponsor.")

    if total_amount < Decimal("0.00"):
        raise ValidationError("Total sponsorship amount cannot be negative.")

    problem_summary = get_problem_summary(
        problem_id=problem_statement_id, institution_id=sponsor.institution_id
    )
    if problem_summary is None:
        raise ValidationError("Problem statement not found within institution.")
    if problem_summary.sponsor_id and problem_summary.sponsor_id != sponsor.id:
        raise ValidationError("Problem statement belongs to a different sponsor.")

    if agreement_document is not None:
        validate_uploaded_file(
            agreement_document,
            allowed_mimes=AGREEMENT_ALLOWED_MIMES,
            max_bytes=AGREEMENT_MAX_BYTES,
        )

    agreement = SponsorshipAgreement.objects.create(
        institution=sponsor.institution,
        sponsor=sponsor,
        problem_statement_id=problem_statement_id,
        ip_terms=ip_terms,
        total_amount=total_amount,
        agreement_document=agreement_document or "",
        status=status,
        signed_at=timezone.now() if status == SponsorshipAgreement.Status.ACTIVE else None,
    )

    create_audit_log(
        institution=sponsor.institution,
        actor=actor,
        action="sponsorship_agreement_created",
        target=agreement,
        after={
            "sponsor_id": str(sponsor.id),
            "total_amount": str(total_amount),
            "status": status,
        },
        ip_address=ip_address,
    )
    return agreement


@transaction.atomic
def add_payment_milestone(
    *,
    agreement_id: uuid.UUID,
    title: str,
    amount: Decimal,
    due_date: date,
    actor,
    reference_note: str = "",
    ip_address: str | None = None,
) -> PaymentMilestone:
    """Adds a payment milestone ensuring total scheduled amount never exceeds total_amount."""
    agreement = SponsorshipAgreement.objects.select_for_update().get(
        id=agreement_id, institution=actor.institution
    )
    is_manager = user_has_any_role(actor, (ROLE_COORDINATOR, ROLE_ADMIN))
    if not is_manager and agreement.sponsor.contact_person_id != actor.id:
        raise PermissionDenied("You cannot modify another sponsor's payment schedule.")

    if amount <= Decimal("0.00"):
        raise ValidationError("Payment milestone amount must be greater than zero.")

    existing_total = agreement.payment_milestones.aggregate(total=Sum("amount"))[
        "total"
    ] or Decimal("0.00")
    if existing_total + amount > agreement.total_amount:
        raise ValidationError("Sum of payment milestones cannot exceed the agreement total_amount.")

    milestone = PaymentMilestone.objects.create(
        institution=agreement.institution,
        agreement=agreement,
        title=title,
        amount=amount,
        due_date=due_date,
        reference_note=reference_note,
    )
    create_audit_log(
        institution=agreement.institution,
        actor=actor,
        action="payment_milestone_added",
        target=milestone,
        after={"title": title, "amount": str(amount), "due_date": due_date.isoformat()},
        ip_address=ip_address,
    )
    return milestone


@transaction.atomic
def mark_payment_milestone_paid(
    *,
    milestone_id: uuid.UUID,
    actor,
    reference_note: str = "",
    ip_address: str | None = None,
) -> PaymentMilestone:
    """Marks a payment milestone as paid (Coordinator/Admin only)."""
    if not user_has_any_role(actor, (ROLE_COORDINATOR, ROLE_ADMIN)):
        raise PermissionDenied("Only Project Coordinators or Administrators can record payments.")

    milestone = PaymentMilestone.objects.select_for_update().get(
        id=milestone_id, institution=actor.institution
    )
    if milestone.paid_at is not None:
        raise ValidationError("Payment milestone is already marked as paid.")

    milestone.paid_at = timezone.now()
    if reference_note:
        milestone.reference_note = reference_note
    milestone.save(update_fields=["paid_at", "reference_note", "updated_at"])

    create_audit_log(
        institution=milestone.institution,
        actor=actor,
        action="payment_milestone_paid",
        target=milestone,
        after={"paid_at": milestone.paid_at.isoformat(), "amount": str(milestone.amount)},
        ip_address=ip_address,
    )
    send_notification(
        event="payment_milestone_paid",
        recipients=[milestone.agreement.sponsor.contact_person],
        title=f"Payment recorded: {milestone.title}",
        message=f"Payment milestone '{milestone.title}' ({milestone.amount}) has been recorded.",
        context={"milestone_id": str(milestone.id)},
    )
    return milestone
