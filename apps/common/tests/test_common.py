"""Tests for multi-tenancy, AuditLog immutability, notifications, and seed_data."""

import pytest
from django.contrib.auth.models import Group
from django.core.exceptions import ImproperlyConfigured, PermissionDenied, ValidationError
from django.core.management import call_command
from django.test import override_settings
from django.urls import reverse

from apps.accounts.models import CustomUser
from apps.accounts.roles import CANONICAL_ROLES
from apps.common.fields import decrypt_value, encrypt_value
from apps.common.models import AuditLog, ConsentRecord, Institution, Notification
from apps.common.services import create_audit_log, send_notification


@pytest.mark.django_db
def test_audit_log_is_immutable(db):
    inst = Institution.objects.create(name="Uni A", slug="uni-a")
    entry = create_audit_log(institution=inst, action="test_action", target_type="TestObj")

    entry.action = "tampered"
    with pytest.raises(ValidationError):
        entry.save()

    with pytest.raises(PermissionDenied):
        entry.delete()

    with pytest.raises(PermissionDenied):
        AuditLog.objects.filter(pk=entry.pk).update(action="tampered")

    with pytest.raises(PermissionDenied):
        AuditLog.objects.filter(pk=entry.pk).delete()


@pytest.mark.django_db
def test_institution_scoping_isolates_tenants():
    inst_a = Institution.objects.create(name="Uni A", slug="uni-a")
    inst_b = Institution.objects.create(name="Uni B", slug="uni-b")
    user_a = CustomUser.objects.create_user(
        username="ua", password="Password123!", institution=inst_a
    )
    user_b = CustomUser.objects.create_user(
        username="ub", password="Password123!", institution=inst_b
    )

    ConsentRecord.objects.create(
        institution=inst_a,
        user=user_a,
        purpose=ConsentRecord.Purpose.ACADEMIC_MANAGEMENT,
        granted=True,
    )
    ConsentRecord.objects.create(
        institution=inst_b,
        user=user_b,
        purpose=ConsentRecord.Purpose.ACADEMIC_MANAGEMENT,
        granted=True,
    )

    assert ConsentRecord.objects.for_institution(inst_a).count() == 1
    assert ConsentRecord.objects.for_institution(inst_a).first().user == user_a
    assert ConsentRecord.objects.for_institution(None).count() == 0


@pytest.mark.django_db
def test_inactive_institution_blocks_authenticated_user(client):
    inst = Institution.objects.create(name="Suspended Uni", slug="suspended", is_active=False)
    user = CustomUser.objects.create_user(
        username="stu_susp", password="Password123!", institution=inst
    )
    client.force_login(user)

    response = client.get(reverse("accounts:dashboard"))
    assert response.status_code == 403


@pytest.mark.django_db
def test_send_notification_persists_records():
    inst = Institution.objects.create(name="Uni N", slug="uni-n")
    user = CustomUser.objects.create_user(
        username="notif_user", email="n@uni.local", password="Password123!", institution=inst
    )
    notes = send_notification(
        event="welcome",
        recipients=[user],
        title="Welcome",
        message="Account created",
    )
    assert len(notes) == 1
    assert Notification.objects.for_institution(inst).count() == 1


@pytest.mark.django_db
def test_seed_data_command_is_idempotent():
    call_command("seed_data")
    call_command("seed_data")

    assert Institution.objects.filter(slug="default-university").count() == 1
    assert Group.objects.filter(name__in=CANONICAL_ROLES).count() == 7
    assert CustomUser.objects.filter(institution__slug="default-university").count() == 7


@pytest.mark.django_db
def test_seed_data_with_full_demo_populates_all_sections_idempotently():
    from apps.archive.models import ShowcasePermission
    from apps.evaluations.models import Moderation
    from apps.problems.models import ProblemStatement
    from apps.teams.models import Team

    call_command("seed_data", with_full_demo=True)
    call_command("seed_data", with_full_demo=True)

    assert ProblemStatement.objects.filter(institution__slug="default-university").count() == 11
    assert Team.objects.filter(institution__slug="default-university").count() == 5
    assert Moderation.objects.filter(status=Moderation.Status.PENDING).count() == 1
    assert ShowcasePermission.objects.filter(is_public=True).count() == 3


@pytest.mark.django_db
@override_settings(ALLOWED_HOSTS=["testserver", "inactive.testserver"])
def test_inactive_domain_blocks_unauthenticated_page_but_allows_health(client):
    Institution.objects.create(
        name="Inactive Portal",
        slug="inactive-portal",
        domain="inactive.testserver",
        is_active=False,
    )
    resp = client.get(reverse("home"), HTTP_HOST="inactive.testserver")
    assert resp.status_code == 403

    health_resp = client.get(reverse("health"), HTTP_HOST="inactive.testserver")
    assert health_resp.status_code == 200


@pytest.mark.django_db
def test_user_without_institution_is_blocked_unless_superuser(client):
    user = CustomUser.objects.create_user(username="orphan_user", password="Password123!")
    client.force_login(user)
    resp = client.get(reverse("accounts:dashboard"))
    assert resp.status_code == 403


@pytest.mark.django_db
def test_home_view_renders_empty_and_seeded_institutional_data(client):
    empty_resp = client.get(reverse("home"))
    assert empty_resp.status_code == 200
    assert "Academic rigor meets real-world engineering." in empty_resp.content.decode()

    call_command("seed_data", with_full_demo=True)
    seeded_resp = client.get(reverse("home"))
    html = seeded_resp.content.decode()
    assert seeded_resp.status_code == 200
    assert "5,50,000" in html
    assert "Bharat AgriTech Solutions Pvt. Ltd." in html
    assert "Smart Metro Feeder E-Rickshaw Demand" in html
    assert "Autonomous Greenhouse Drone Thermal Stress" in html
    assert "Rural Primary Health Centre Triage" not in html  # submitted, not published


@pytest.mark.django_db
def test_authenticated_home_preserves_centered_width_while_dashboard_uses_full_width(client):
    call_command("seed_data", with_demo_users=True)
    user = CustomUser.objects.get(username="student1")
    client.force_login(user)

    home_html = client.get(reverse("home")).content.decode()
    assert "max-w-7xl w-full mx-auto px-4 sm:px-6 lg:px-8 py-6 gap-6" in home_html
    assert 'aria-label="Sidebar navigation"' not in home_html

    dash_html = client.get(reverse("accounts:dashboard")).content.decode()
    assert 'aria-label="Sidebar navigation"' in dash_html
    assert "max-w-7xl w-full mx-auto px-4 sm:px-6 lg:px-8 py-6 gap-6" not in dash_html


def test_field_encryption_derives_from_strong_secret_key_in_production_and_rejects_default():
    with override_settings(
        DEBUG=False,
        SETTINGS_MODULE="config.settings.production",
        FIELD_ENCRYPTION_KEY="",
        SECRET_KEY="a-real-render-generated-secret-key-for-testing-only",
    ):
        token = encrypt_value("27AABCB1234D1Z5")
        assert token and token.startswith("enc::")
        assert decrypt_value(token) == "27AABCB1234D1Z5"

    with (
        override_settings(
            DEBUG=False,
            SETTINGS_MODULE="config.settings.production",
            FIELD_ENCRYPTION_KEY="",
            SECRET_KEY="insecure-build-only-key",
        ),
        pytest.raises(ImproperlyConfigured),
    ):
        encrypt_value("27AABCB1234D1Z5")
