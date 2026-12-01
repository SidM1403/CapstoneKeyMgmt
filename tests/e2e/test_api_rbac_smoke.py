"""Smoke and RBAC verification tests across DRF API endpoints and OpenAPI schema."""

import pytest
from django.core.management import call_command

from apps.accounts.models import CustomUser
from apps.archive.selectors import get_public_showcase_queryset

PROTECTED_API_ENDPOINTS = [
    "/api/v1/problems/",
    "/api/v1/sponsors/",
    "/api/v1/sponsors/agreements/",
    "/api/v1/sponsors/milestones/",
    "/api/v1/teams/",
    "/api/v1/allocations/",
    "/api/v1/milestones/",
    "/api/v1/deliverables/",
    "/api/v1/supervision/meetings/",
    "/api/v1/supervision/repositories/",
    "/api/v1/archive/",
]


@pytest.mark.django_db
def test_api_endpoints_enforce_authentication_and_public_showcase(client):
    call_command("seed_data", with_full_demo=True)

    for url in PROTECTED_API_ENDPOINTS:
        resp = client.get(url)
        assert resp.status_code in (401, 403), (
            f"Expected auth failure on {url}, got {resp.status_code}"
        )

    showcase_list = client.get("/api/v1/showcase/")
    assert showcase_list.status_code == 200
    assert len(showcase_list.json()["results"]) == 3

    entry = get_public_showcase_queryset().first()
    assert entry is not None
    showcase_detail = client.get(f"/api/v1/showcase/{entry.pk}/")
    assert showcase_detail.status_code == 200

    schema_resp = client.get("/api/v1/schema/")
    assert schema_resp.status_code == 200


@pytest.mark.django_db
def test_coordinator_and_student_api_list_views_succeed(client):
    call_command("seed_data", with_full_demo=True)

    coordinator = CustomUser.objects.get(username="coordinator1")
    client.force_login(coordinator)
    for url in PROTECTED_API_ENDPOINTS:
        resp = client.get(url)
        assert resp.status_code == 200, f"Coordinator failed on {url}: {resp.status_code}"
    assert len(client.get("/api/v1/milestones/").json()["results"]) >= 3

    student = CustomUser.objects.get(username="student1")
    client.force_login(student)
    for url in (
        "/api/v1/problems/",
        "/api/v1/teams/",
        "/api/v1/milestones/",
        "/api/v1/deliverables/",
        "/api/v1/supervision/meetings/",
        "/api/v1/supervision/repositories/",
    ):
        resp = client.get(url)
        assert resp.status_code == 200, f"Student failed on {url}: {resp.status_code}"
