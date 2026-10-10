"""Factories for sponsors, agreements, and payment milestones."""

from datetime import date, timedelta
from decimal import Decimal

import factory

from apps.accounts.roles import ROLE_SPONSOR
from apps.accounts.tests.factories import InstitutionFactory, UserFactory
from apps.sponsors.models import PaymentMilestone, Sponsor, SponsorshipAgreement


class SponsorFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = Sponsor

    institution = factory.SubFactory(InstitutionFactory)
    company_name = factory.Sequence(lambda n: f"Acme Labs {n}")
    contact_person = factory.SubFactory(
        UserFactory,
        institution=factory.SelfAttribute("..institution"),
        role=ROLE_SPONSOR,
    )
    industry = "Software"
    website = "https://acme.example"
    tax_or_registration_id = "GSTIN-29ABCDE1234F1Z5"
    is_verified = True


class SponsorshipAgreementFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = SponsorshipAgreement

    institution = factory.LazyAttribute(lambda o: o.sponsor.institution)
    sponsor = factory.SubFactory(SponsorFactory)
    problem_statement = factory.SubFactory(
        "apps.problems.tests.factories.ProblemStatementFactory",
        institution=factory.SelfAttribute("..institution"),
        sponsor=factory.SelfAttribute("..sponsor"),
        is_sponsored=True,
    )
    ip_terms = "University retains academic publication rights; sponsor gets commercial license."
    total_amount = Decimal("100000.00")
    status = SponsorshipAgreement.Status.ACTIVE


class PaymentMilestoneFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = PaymentMilestone

    institution = factory.LazyAttribute(lambda o: o.agreement.institution)
    agreement = factory.SubFactory(SponsorshipAgreementFactory)
    title = "Phase 1 Kickoff"
    amount = Decimal("25000.00")
    due_date = factory.LazyFunction(lambda: date.today() + timedelta(days=30))
