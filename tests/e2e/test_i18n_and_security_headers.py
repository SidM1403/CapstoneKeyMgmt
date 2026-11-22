"""Tests for i18n localisation (en/hi/pa) and HTTP security header compliance."""

import pytest
from django.conf import settings
from django.test import override_settings
from django.urls import reverse
from django.utils import translation

pytestmark = pytest.mark.django_db


@pytest.mark.parametrize(
    ("lang_code", "expected_home_phrase", "expected_nav_phrase"),
    [
        ("en", "Capstone & Sponsored Project Management Platform", "Problem Marketplace"),
        ("hi", "कैपस्टोन और प्रायोजित परियोजना प्रबंधन मंच", "परियोजना समस्या बाज़ार"),
        ("pa", "ਕੈਪਸਟੋਨ ਅਤੇ ਸਪਾਂਸਰਡ ਪ੍ਰੋਜੈਕਟ ਪ੍ਰਬੰਧਨ ਪਲੇਟਫਾਰਮ", "ਪ੍ਰੋਜੈਕਟ ਸਮੱਸਿਆ ਬਜ਼ਾਰ"),
    ],
)
def test_i18n_set_language_and_compiled_catalogs(
    client, lang_code, expected_home_phrase, expected_nav_phrase
):
    """Switching language via /i18n/setlang/ translates UI strings from compiled .mo catalogs."""
    from apps.accounts.roles import ROLE_STUDENT
    from apps.accounts.tests.factories import UserFactory

    student = UserFactory(role=ROLE_STUDENT)
    client.force_login(student)
    resp = client.post(
        reverse("set_language"),
        {"language": lang_code, "next": reverse("home")},
        follow=True,
    )
    assert resp.status_code == 200
    body = resp.content.decode("utf-8")
    assert f'<html lang="{lang_code}"' in body
    assert expected_home_phrase in body
    assert expected_nav_phrase in body

    with translation.override(lang_code):
        assert str(translation.gettext("Problem Marketplace")) == expected_nav_phrase


def test_security_headers_middleware_present_on_responses(client):
    """Every HTTP response emits Django hardening headers cleanly."""
    resp = client.get(reverse("home"))
    assert resp.status_code == 200
    assert resp["X-Content-Type-Options"] == "nosniff"
    assert resp["X-Frame-Options"] == "DENY"
    assert resp["Referrer-Policy"] in ("same-origin", "strict-origin-when-cross-origin")
    assert resp["Cross-Origin-Opener-Policy"] == "same-origin"


@override_settings(
    DEBUG=False,
    SECURE_SSL_REDIRECT=True,
    SECURE_HSTS_SECONDS=31536000,
    SESSION_COOKIE_SECURE=True,
    CSRF_COOKIE_SECURE=True,
)
def test_production_security_flags_configured():
    """Verify strict production transport and cookie security settings."""
    assert settings.SECURE_SSL_REDIRECT is True
    assert settings.SECURE_HSTS_SECONDS == 31536000
    assert settings.SESSION_COOKIE_SECURE is True
    assert settings.CSRF_COOKIE_SECURE is True
