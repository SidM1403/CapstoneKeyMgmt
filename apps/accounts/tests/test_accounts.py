"""Tests for RBAC roles, login rate limiting, TOTP MFA enforcement, and DPDP endpoints."""

import pytest
from django.core.cache import cache
from django.core.exceptions import ValidationError
from django.test import override_settings
from django.urls import reverse
from django_otp.oath import TOTP
from django_otp.plugins.otp_totp.models import TOTPDevice

from apps.accounts.roles import ROLE_COORDINATOR, ROLE_SPONSOR, ROLE_STUDENT
from apps.accounts.services import assign_role
from apps.accounts.tests.factories import UserFactory
from apps.common.models import AuditLog, ConsentRecord


@pytest.mark.django_db
def test_assign_role_syncs_sponsor_flag_and_rejects_unknown():
    sponsor = UserFactory()
    assign_role(user=sponsor, role_name=ROLE_SPONSOR)
    sponsor.refresh_from_db()
    assert sponsor.is_external is True
    assert sponsor.is_sponsor is True

    with pytest.raises(ValidationError):
        assign_role(user=sponsor, role_name="NonExistentRole")


@pytest.mark.django_db
def test_role_required_mixin_enforces_403_for_student(client):
    student = UserFactory(role=ROLE_STUDENT)
    coordinator = UserFactory(role=ROLE_COORDINATOR)

    client.force_login(student)
    assert client.get(reverse("accounts:coordinator_panel")).status_code == 403

    client.force_login(coordinator)
    assert client.get(reverse("accounts:coordinator_panel")).status_code == 200


@pytest.mark.django_db
@override_settings(RATELIMIT_ENABLE=True)
def test_login_rate_limiting_returns_429_after_threshold(client):
    cache.clear()
    UserFactory(username="ratelimit_user")
    url = reverse("accounts:login")

    statuses = []
    for _ in range(7):
        resp = client.post(url, {"username": "ratelimit_user", "password": "wrong-password"})
        statuses.append(resp.status_code)

    assert 429 in statuses


@pytest.mark.django_db
@override_settings(MFA_ENFORCE_ADMIN=True)
def test_mfa_enforced_for_coordinator_and_unlocked_with_totp(client):
    coordinator = UserFactory(role=ROLE_COORDINATOR)
    client.force_login(coordinator)

    # Without a confirmed device, middleware redirects to mfa_setup
    resp = client.get(reverse("accounts:dashboard"))
    assert resp.status_code == 302
    assert reverse("accounts:mfa_setup") in resp.url

    # Setup page creates unconfirmed device
    setup_resp = client.get(reverse("accounts:mfa_setup"))
    assert setup_resp.status_code == 200
    device = TOTPDevice.objects.get(user=coordinator, confirmed=False)

    totp = TOTP(device.bin_key, step=device.step, t0=device.t0, digits=device.digits)
    code = f"{totp.token():06d}"

    verify_post = client.post(reverse("accounts:mfa_setup"), {"token": code})
    assert verify_post.status_code == 302
    assert reverse("accounts:dashboard") in verify_post.url

    # Now verified session accesses dashboard cleanly
    dash_resp = client.get(reverse("accounts:dashboard"))
    assert dash_resp.status_code == 200


@pytest.mark.django_db
def test_dpdp_consent_export_and_anonymization(client):
    student = UserFactory(
        role=ROLE_STUDENT, first_name="Asha", last_name="Verma", phone="9999999999"
    )
    client.force_login(student)

    # Grant consent
    consent_resp = client.post(
        reverse("accounts:privacy"),
        {"purpose": ConsentRecord.Purpose.ACADEMIC_MANAGEMENT, "granted": "true"},
    )
    assert consent_resp.status_code == 302
    assert ConsentRecord.objects.filter(user=student, granted=True).count() == 1

    # Export personal data JSON
    export_resp = client.get(reverse("accounts:privacy_export"))
    assert export_resp.status_code == 200
    data = export_resp.json()
    assert data["username"] == student.username
    assert data["first_name"] == "Asha"
    assert len(data["consents"]) == 1

    # Request anonymization
    delete_resp = client.post(reverse("accounts:privacy_delete"))
    assert delete_resp.status_code == 302

    student.refresh_from_db()
    assert student.is_anonymized is True
    assert student.is_active is False
    assert student.email == ""
    assert student.first_name == "Anonymized"
    assert AuditLog.objects.filter(action="dpdp_erasure_request", target_id=student.id).exists()


@pytest.mark.django_db
@override_settings(MFA_ENFORCE_ADMIN=True)
def test_mfa_verify_flow_for_existing_confirmed_device(client):
    from apps.accounts.roles import ROLE_ADMIN

    admin_user = UserFactory(role=ROLE_ADMIN)
    device = TOTPDevice.objects.create(user=admin_user, name="default", confirmed=True)
    client.force_login(admin_user)

    resp = client.get(reverse("accounts:dashboard"))
    assert resp.status_code == 302
    assert reverse("accounts:mfa_verify") in resp.url

    # Bad token returns 400 and triggers django-otp cooldown
    bad_resp = client.post(reverse("accounts:mfa_verify"), {"token": "000000"})
    assert bad_resp.status_code == 400

    # Clear cooldown timestamp to simulate waiting past throttle window, then verify valid token
    device.refresh_from_db()
    device.throttling_failure_timestamp = None
    device.throttling_failure_count = 0
    device.save(update_fields=["throttling_failure_timestamp", "throttling_failure_count"])

    totp = TOTP(device.bin_key, step=device.step, t0=device.t0, digits=device.digits)
    good_resp = client.post(reverse("accounts:mfa_verify"), {"token": f"{totp.token():06d}"})
    assert good_resp.status_code == 302
    assert reverse("accounts:dashboard") in good_resp.url
    assert client.get(reverse("accounts:dashboard")).status_code == 200


@pytest.mark.django_db
def test_create_institution_user_and_drf_permissions():
    from types import SimpleNamespace

    from rest_framework.test import APIRequestFactory

    from apps.accounts.services import create_institution_user
    from apps.accounts.tests.factories import InstitutionFactory
    from apps.common.permissions import HasRolePermission, IsSameInstitution

    inst_a = InstitutionFactory()
    inst_b = InstitutionFactory()
    user_a = create_institution_user(
        institution=inst_a,
        username="stu_svc",
        email="stu_svc@uni.local",
        password="Password123!",
        role_name=ROLE_STUDENT,
        department="CSE",
        enrollment_number="2023CSE099",
    )
    assert user_a.has_role(ROLE_STUDENT)

    req = APIRequestFactory().get("/")
    req.user = user_a

    perm = HasRolePermission()
    assert perm.has_permission(req, SimpleNamespace(required_roles=(ROLE_STUDENT,))) is True
    assert perm.has_permission(req, SimpleNamespace(required_roles=(ROLE_COORDINATOR,))) is False

    inst_perm = IsSameInstitution()
    assert inst_perm.has_object_permission(req, None, SimpleNamespace(institution_id=inst_a.id))
    assert not inst_perm.has_object_permission(req, None, SimpleNamespace(institution_id=inst_b.id))


@pytest.mark.django_db
def test_profile_update_logout_and_privacy_page(client):
    student = UserFactory(role=ROLE_STUDENT)
    client.force_login(student)

    # Privacy dashboard GET
    assert client.get(reverse("accounts:privacy")).status_code == 200

    # Profile GET & POST
    assert client.get(reverse("accounts:profile")).status_code == 200
    update_resp = client.post(
        reverse("accounts:profile"),
        {
            "first_name": "Siddhant",
            "last_name": "Maurya",
            "phone": "9876543210",
            "department": "CSE",
            "expertise_areas": "Django, PostgreSQL, ML",
        },
    )
    assert update_resp.status_code == 302
    student.refresh_from_db()
    assert student.first_name == "Siddhant"
    assert student.expertise_areas == ["Django", "PostgreSQL", "ML"]
    assert AuditLog.objects.filter(action="profile_updated", target_id=student.id).exists()

    # Logout POST
    logout_resp = client.post(reverse("accounts:logout"))
    assert logout_resp.status_code == 302
    assert client.get(reverse("accounts:dashboard")).status_code == 302


@pytest.mark.django_db
def test_mfa_edge_cases_and_institution_queryset_mixin(rf):
    from django.views.generic import ListView

    from apps.accounts.models import CustomUser
    from apps.accounts.tests.factories import InstitutionFactory
    from apps.common.models import ConsentRecord
    from apps.common.permissions import InstitutionQuerysetMixin

    inst_a = InstitutionFactory()
    inst_b = InstitutionFactory()
    user_a = UserFactory(institution=inst_a, role=ROLE_STUDENT)
    user_b = UserFactory(institution=inst_b, role=ROLE_STUDENT)
    ConsentRecord.objects.create(
        institution=inst_a,
        user=user_a,
        purpose=ConsentRecord.Purpose.PUBLIC_SHOWCASE,
        granted=True,
    )
    ConsentRecord.objects.create(
        institution=inst_b,
        user=user_b,
        purpose=ConsentRecord.Purpose.PUBLIC_SHOWCASE,
        granted=True,
    )

    class ScopedConsentListView(InstitutionQuerysetMixin, ListView):
        model = ConsentRecord

    req = rf.get("/")
    req.user = user_a
    req.institution = inst_a
    view = ScopedConsentListView()
    view.request = req
    qs = view.get_queryset()
    assert qs.count() == 1
    assert qs.first().user == user_a

    # Also verify MFAVerifyView redirects to setup if no confirmed device exists
    from django.test import Client

    c = Client()
    c.force_login(user_a)
    assert c.get(reverse("accounts:mfa_verify")).status_code == 302
    assert c.post(reverse("accounts:mfa_setup"), {"token": "000000"}).status_code == 400
    assert CustomUser.objects.filter(pk=user_a.pk).exists()
