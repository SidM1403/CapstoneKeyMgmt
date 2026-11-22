"""Structural WCAG 2.2 AA accessibility assertions across core rendered templates."""

import re

import pytest
from django.urls import reverse

from apps.accounts.roles import ROLE_COORDINATOR, ROLE_EXAMINER, ROLE_STUDENT
from apps.accounts.tests.factories import InstitutionFactory, UserFactory

pytestmark = pytest.mark.django_db


def _assert_wcag_baseline(html: str, expected_lang: str = "en") -> None:
    assert f'<html lang="{expected_lang}"' in html
    assert '<meta name="viewport"' in html
    assert 'href="#main-content"' in html
    assert '<main id="main-content"' in html
    h1_matches = re.findall(r"<h1\b", html, flags=re.IGNORECASE)
    assert len(h1_matches) == 1, f"Expected exactly 1 <h1> heading, got {len(h1_matches)}"
    assert "<header" in html
    assert "<nav" in html
    assert "<footer" in html


@pytest.mark.parametrize(
    ("url_name", "role"),
    [
        ("home", None),
        ("showcase:list", None),
        ("accounts:login", None),
        ("problems:list", ROLE_STUDENT),
        ("teams:dashboard", ROLE_STUDENT),
        ("allocations:list", ROLE_STUDENT),
        ("milestones:board", ROLE_STUDENT),
        ("supervision:dashboard", ROLE_STUDENT),
        ("similarity:queue", ROLE_COORDINATOR),
        ("evaluations:examiner_queue", ROLE_EXAMINER),
        ("archive:list", ROLE_COORDINATOR),
        ("dashboards:department", ROLE_COORDINATOR),
    ],
)
def test_rendered_pages_meet_wcag_structural_baseline(client, url_name, role):
    """Core public and authenticated templates have valid landmarks, lang, and skip links."""
    if role is not None:
        inst = InstitutionFactory()
        user = UserFactory(institution=inst, role=role)
        client.force_login(user)

    response = client.get(reverse(url_name))
    assert response.status_code == 200
    html = response.content.decode("utf-8")
    _assert_wcag_baseline(html)


def test_login_form_controls_have_labels_and_csrf(client):
    """Login page renders explicit labels for form inputs and CSRF protection."""
    response = client.get(reverse("accounts:login"))
    assert response.status_code == 200
    html = response.content.decode("utf-8")
    assert "csrfmiddlewaretoken" in html
    assert "<label" in html
    assert "id_username" in html or 'name="login"' in html or 'name="username"' in html
