"""Tests for sponsor encryption, verification, agreements, payments, and isolation."""

from datetime import date, timedelta
from decimal import Decimal

import pytest
from django.core.exceptions import PermissionDenied, ValidationError
from django.core.files.uploadedfile import SimpleUploadedFile
from django.db import connection
from django.urls import reverse
from rest_framework.test import APIClient

from apps.accounts.roles import ROLE_COORDINATOR, ROLE_EXAMINER, ROLE_SPONSOR, ROLE_STUDENT
from apps.accounts.tests.factories import InstitutionFactory, UserFactory
from apps.common.models import AuditLog, Notification
from apps.problems.tests.factories import ProblemStatementFactory
from apps.sponsors.models import Sponsor
from apps.sponsors.services import (
    add_payment_milestone,
    create_sponsorship_agreement,
    mark_payment_milestone_paid,
    onboard_sponsor,
    verify_sponsor,
)
from apps.sponsors.tests.factories import SponsorFactory, SponsorshipAgreementFactory


@pytest.mark.django_db
def test_sponsor_tax_id_is_encrypted_at_rest():
    inst = InstitutionFactory()
    user = UserFactory(institution=inst, role=ROLE_SPONSOR)
    sponsor = onboard_sponsor(
        user=user,
        institution=inst,
        company_name="FinCorp",
        industry="FinTech",
        tax_or_registration_id="SECRET-TAX-999",
    )

    with connection.cursor() as cursor:
        cursor.execute(
            "SELECT tax_or_registration_id FROM sponsors_sponsor WHERE id = %s",
            [str(sponsor.id).replace("-", "")],
        )
        raw_db_value = cursor.fetchone()[0]

    assert raw_db_value.startswith("enc::")
    assert "SECRET-TAX-999" not in raw_db_value
    sponsor.refresh_from_db()
    assert sponsor.tax_or_registration_id == "SECRET-TAX-999"


@pytest.mark.django_db
def test_sponsor_verification_gate_and_audit_log():
    inst = InstitutionFactory()
    sponsor_user = UserFactory(institution=inst, role=ROLE_SPONSOR)
    student = UserFactory(institution=inst, role=ROLE_STUDENT)
    coordinator = UserFactory(institution=inst, role=ROLE_COORDINATOR)

    sponsor = onboard_sponsor(
        user=sponsor_user,
        institution=inst,
        company_name="BioTech Inc",
        industry="Healthcare",
    )
    assert sponsor.is_verified is False

    with pytest.raises(PermissionDenied):
        verify_sponsor(sponsor_id=sponsor.id, actor=student, approve=True)

    verified = verify_sponsor(sponsor_id=sponsor.id, actor=coordinator, approve=True)
    assert verified.is_verified is True
    assert AuditLog.objects.filter(action="sponsor_verified", target_id=sponsor.id).exists()
    assert Notification.objects.filter(recipient=sponsor_user).exists()


@pytest.mark.django_db
def test_agreement_pdf_validation_and_payment_decimal_bounds(client):
    inst = InstitutionFactory()
    sponsor = SponsorFactory(institution=inst, is_verified=True)
    coordinator = UserFactory(institution=inst, role=ROLE_COORDINATOR)
    problem = ProblemStatementFactory(
        institution=inst,
        submitted_by=sponsor.contact_person,
        sponsor=sponsor,
        is_sponsored=True,
    )

    spoofed_pdf = SimpleUploadedFile(
        "fake.pdf", b"MZ\x90\x00not-a-pdf", content_type="application/pdf"
    )
    with pytest.raises(ValidationError):
        create_sponsorship_agreement(
            sponsor=sponsor,
            problem_statement_id=problem.id,
            ip_terms="Standard IP",
            total_amount=Decimal("50000.00"),
            agreement_document=spoofed_pdf,
            actor=sponsor.contact_person,
        )

    valid_pdf = SimpleUploadedFile(
        "agreement.pdf", b"%PDF-1.4\n1 0 obj\n<<>>\nendobj", content_type="application/pdf"
    )
    agreement = create_sponsorship_agreement(
        sponsor=sponsor,
        problem_statement_id=problem.id,
        ip_terms="Standard IP",
        total_amount=Decimal("50000.00"),
        agreement_document=valid_pdf,
        actor=sponsor.contact_person,
    )

    m1 = add_payment_milestone(
        agreement_id=agreement.id,
        title="Tranche 1",
        amount=Decimal("30000.00"),
        due_date=date.today() + timedelta(days=15),
        actor=sponsor.contact_person,
    )
    with pytest.raises(ValidationError):
        add_payment_milestone(
            agreement_id=agreement.id,
            title="Excess Tranche",
            amount=Decimal("25000.00"),
            due_date=date.today() + timedelta(days=30),
            actor=sponsor.contact_person,
        )

    paid = mark_payment_milestone_paid(
        milestone_id=m1.id, actor=coordinator, reference_note="UTR-8812"
    )
    assert paid.is_paid is True
    with pytest.raises(ValidationError):
        mark_payment_milestone_paid(milestone_id=m1.id, actor=coordinator)

    # Download works for owner sponsor
    client.force_login(sponsor.contact_person)
    dl_resp = client.get(reverse("sponsors:agreement_download", kwargs={"pk": agreement.pk}))
    assert dl_resp.status_code == 200


@pytest.mark.django_db
def test_cross_sponsor_and_role_isolation_on_views_and_api(client):
    inst = InstitutionFactory()
    sponsor_a = SponsorFactory(institution=inst)
    sponsor_b = SponsorFactory(institution=inst)
    agreement_a = SponsorshipAgreementFactory(sponsor=sponsor_a)
    student = UserFactory(institution=inst, role=ROLE_STUDENT)
    examiner = UserFactory(institution=inst, role=ROLE_EXAMINER)

    # Student and Examiner blocked from sponsor portal
    for user in (student, examiner):
        client.force_login(user)
        assert client.get(reverse("sponsors:portal")).status_code == 403

    # Sponsor B cannot see or download Sponsor A's agreement via API or view
    client.force_login(sponsor_b.contact_person)
    assert (
        client.get(
            reverse("sponsors:agreement_download", kwargs={"pk": agreement_a.pk})
        ).status_code
        == 404
    )

    api = APIClient()
    api.force_authenticate(user=sponsor_b.contact_person)
    list_resp = api.get("/api/v1/sponsors/agreements/")
    assert list_resp.status_code == 200
    assert list_resp.json()["count"] == 0
    assert api.get(f"/api/v1/sponsors/agreements/{agreement_a.id}/").status_code == 404
    assert (
        api.post(f"/api/v1/sponsors/{sponsor_b.id}/verify/", {"approve": True}).status_code == 403
    )
    assert Sponsor.objects.for_institution(inst).count() == 2


@pytest.mark.django_db
def test_sponsor_html_views_and_api_end_to_end(client):
    inst = InstitutionFactory()
    sponsor_user = UserFactory(institution=inst, role=ROLE_SPONSOR)
    coordinator = UserFactory(institution=inst, role=ROLE_COORDINATOR)

    # Sponsor onboarding via HTML
    client.force_login(sponsor_user)
    assert client.get(reverse("sponsors:onboard")).status_code == 200
    onboard_resp = client.post(
        reverse("sponsors:onboard"),
        {
            "company_name": "Nova Robotics",
            "industry": "Robotics",
            "website": "https://novarobotics.example",
            "tax_or_registration_id": "TAX-777",
        },
    )
    assert onboard_resp.status_code == 302
    assert client.get(reverse("sponsors:portal")).status_code == 200
    sponsor = Sponsor.objects.get(contact_person=sponsor_user)

    # Coordinator verifies sponsor via HTML queue
    client.force_login(coordinator)
    assert client.get(reverse("sponsors:manage")).status_code == 200
    assert (
        client.post(
            reverse("sponsors:verify", kwargs={"pk": sponsor.pk}), {"approve": "true"}
        ).status_code
        == 302
    )
    sponsor.refresh_from_db()
    assert sponsor.is_verified is True

    # Problem + agreement + payment milestone via HTML
    problem = ProblemStatementFactory(
        institution=inst,
        submitted_by=sponsor_user,
        sponsor=sponsor,
        is_sponsored=True,
    )
    client.force_login(sponsor_user)
    assert client.get(reverse("sponsors:agreement_create")).status_code == 200
    ag_resp = client.post(
        reverse("sponsors:agreement_create"),
        {
            "problem_statement": str(problem.id),
            "ip_terms": "Joint IP",
            "total_amount": "80000.00",
            "status": "active",
        },
    )
    assert ag_resp.status_code == 302
    agreement = sponsor.agreements.first()

    assert (
        client.get(
            reverse("sponsors:milestone_create", kwargs={"agreement_id": agreement.pk})
        ).status_code
        == 200
    )
    ms_resp = client.post(
        reverse("sponsors:milestone_create", kwargs={"agreement_id": agreement.pk}),
        {
            "title": "Deliverable 1",
            "amount": "40000.00",
            "due_date": (date.today() + timedelta(days=20)).isoformat(),
            "reference_note": "Initial",
        },
    )
    assert ms_resp.status_code == 302
    milestone = agreement.payment_milestones.first()

    # Coordinator marks paid via API and HTML
    api = APIClient()
    api.force_authenticate(user=coordinator)
    assert api.get("/api/v1/sponsors/").status_code == 200
    paid_resp = api.post(
        f"/api/v1/sponsors/milestones/{milestone.id}/mark_paid/",
        {"reference_note": "NEFT-900"},
        format="json",
    )
    assert paid_resp.status_code == 200
    milestone.refresh_from_db()
    assert milestone.is_paid is True
