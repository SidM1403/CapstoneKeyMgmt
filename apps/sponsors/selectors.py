"""Read queries (selectors) with strict tenant & sponsor isolation."""

from django.db.models import QuerySet

from apps.accounts.roles import ROLE_ADMIN, ROLE_COORDINATOR, ROLE_HOD, ROLE_SPONSOR
from apps.common.permissions import user_has_any_role
from apps.sponsors.models import PaymentMilestone, Sponsor, SponsorshipAgreement


def get_visible_sponsors_for_user(user) -> QuerySet[Sponsor]:
    """Returns sponsors scoped by institution and user role."""
    if not user or not user.is_authenticated or not getattr(user, "institution_id", None):
        return Sponsor.objects.none()

    qs = Sponsor.objects.for_institution(user.institution_id).select_related("contact_person")
    if user_has_any_role(user, (ROLE_COORDINATOR, ROLE_ADMIN, ROLE_HOD)):
        return qs
    if user_has_any_role(user, (ROLE_SPONSOR,)):
        return qs.filter(contact_person=user)
    return Sponsor.objects.none()


def get_visible_agreements_for_user(user) -> QuerySet[SponsorshipAgreement]:
    """Returns sponsorship agreements scoped by institution and ownership."""
    if not user or not user.is_authenticated or not getattr(user, "institution_id", None):
        return SponsorshipAgreement.objects.none()

    qs = (
        SponsorshipAgreement.objects.for_institution(user.institution_id)
        .select_related("sponsor", "problem_statement")
        .prefetch_related("payment_milestones")
    )
    if user_has_any_role(user, (ROLE_COORDINATOR, ROLE_ADMIN, ROLE_HOD)):
        return qs
    if user_has_any_role(user, (ROLE_SPONSOR,)):
        return qs.filter(sponsor__contact_person=user)
    return SponsorshipAgreement.objects.none()


def get_visible_payment_milestones_for_user(user) -> QuerySet[PaymentMilestone]:
    """Returns payment milestones scoped by institution and ownership."""
    if not user or not user.is_authenticated or not getattr(user, "institution_id", None):
        return PaymentMilestone.objects.none()

    qs = PaymentMilestone.objects.for_institution(user.institution_id).select_related(
        "agreement", "agreement__sponsor"
    )
    if user_has_any_role(user, (ROLE_COORDINATOR, ROLE_ADMIN, ROLE_HOD)):
        return qs
    if user_has_any_role(user, (ROLE_SPONSOR,)):
        return qs.filter(agreement__sponsor__contact_person=user)
    return PaymentMilestone.objects.none()
