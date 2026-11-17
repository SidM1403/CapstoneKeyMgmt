"""Tests for Institutional Archive, FTS Search, Showcase Permissions & Cache Invalidation."""

import pytest
from django.core.cache import cache
from django.core.files.uploadedfile import SimpleUploadedFile
from django.urls import reverse
from rest_framework.test import APIClient

from apps.accounts.roles import ROLE_COORDINATOR, ROLE_EXAMINER, ROLE_SPONSOR, ROLE_STUDENT
from apps.accounts.tests.factories import InstitutionFactory, UserFactory
from apps.allocations.tests.factories import ProjectAllocationFactory
from apps.archive.services import archive_project, set_showcase_permission
from apps.common.models import AuditLog
from apps.evaluations.services import submit_evaluation
from apps.evaluations.tests.factories import RubricFactory, VivaScheduleFactory
from apps.problems.models import ProblemStatement
from apps.problems.tests.factories import ProblemStatementFactory
from apps.sponsors.models import Sponsor
from apps.teams.tests.factories import TeamFactory


@pytest.mark.django_db
def test_archive_search_showcase_redaction_and_immediate_cache_invalidation(client):
    cache.clear()
    inst = InstitutionFactory()
    coordinator = UserFactory(institution=inst, role=ROLE_COORDINATOR)
    examiner = UserFactory(institution=inst, role=ROLE_EXAMINER)
    student = UserFactory(institution=inst, role=ROLE_STUDENT)
    sponsor_user = UserFactory(institution=inst, role=ROLE_SPONSOR, is_external=True)

    sponsor = Sponsor.objects.create(
        institution=inst,
        contact_person=sponsor_user,
        company_name="SECRET_ACME_SPONSOR",
        industry="Robotics",
        is_verified=True,
    )
    problem = ProblemStatementFactory(
        institution=inst,
        sponsor=sponsor,
        submitted_by=sponsor_user,
        title="Autonomous Warehouse Fleet",
        department="CSE",
        status=ProblemStatement.Status.ALLOCATED,
    )
    team = TeamFactory(institution=inst, leader=student)
    alloc = ProjectAllocationFactory(institution=inst, team=team, problem_statement=problem)

    # Record an evaluation grade to verify public showcase NEVER exposes grades
    rubric = RubricFactory(institution=inst)
    VivaScheduleFactory(allocation=alloc, examiners=[examiner])
    submit_evaluation(
        allocation_id=alloc.id,
        examiner=examiner,
        rubric_id=rubric.id,
        scores_dict={"design": "37.50", "impl": "54.25"},
        comments="INTERNAL_GRADE_91_75",
    )

    pdf_file = SimpleUploadedFile(
        "final_thesis.pdf",
        b"%PDF-1.4\n1 0 obj << /Type /Catalog >> endobj\n%%EOF\n",
        content_type="application/pdf",
    )
    entry = archive_project(
        allocation_id=alloc.id,
        actor=student,
        abstract="Autonomous swarm coordination using ultra-wideband localization beacons.",
        keywords=["robotics", "uwb", "swarm"],
        outcomes=[{"type": "patent", "title": "UWB Mesh Patent", "url": "", "year": 2026}],
        final_report=pdf_file,
        repository_url="https://github.com/secret-org/secret-repo",
    )

    # Authenticated institutional search returns the archived entry
    client.force_login(coordinator)
    arch_resp = client.get(reverse("archive:list") + "?q=ultra-wideband")
    assert arch_resp.status_code == 200
    assert b"Autonomous Warehouse Fleet" in arch_resp.content
    client.logout()

    # While is_public=False, public showcase HTML & API must omit it and return 404 on detail
    anon_api = APIClient()
    assert client.get(reverse("showcase:list")).status_code == 200
    assert b"Autonomous Warehouse Fleet" not in client.get(reverse("showcase:list")).content
    assert client.get(reverse("showcase:detail", kwargs={"pk": entry.id})).status_code == 404
    assert anon_api.get("/api/v1/showcase/").data["results"] == []
    assert anon_api.get(f"/api/v1/showcase/{entry.id}/").status_code == 404

    # Coordinator publishes with restricted_fields redacting sponsor/repo/report
    set_showcase_permission(
        archive_entry_id=entry.id,
        coordinator=coordinator,
        is_public=True,
        restricted_fields=["sponsor_name", "repository_url", "final_report"],
    )
    assert AuditLog.objects.filter(action="showcase_permission_updated").exists()

    # Public showcase serves it (and populates cache) with restricted_fields stripped & zero grades
    pub_list = client.get(reverse("showcase:list"))
    assert pub_list.status_code == 200
    assert b"Autonomous Warehouse Fleet" in pub_list.content
    assert b"SECRET_ACME_SPONSOR" not in pub_list.content

    pub_detail = client.get(reverse("showcase:detail", kwargs={"pk": entry.id}))
    assert pub_detail.status_code == 200
    body = pub_detail.content.decode("utf-8")
    assert "SECRET_ACME_SPONSOR" not in body
    assert "secret-repo" not in body
    assert "Download Final Report" not in body
    assert "91.75" not in body
    assert "INTERNAL_GRADE_91_75" not in body

    api_detail = anon_api.get(f"/api/v1/showcase/{entry.id}/")
    assert api_detail.status_code == 200
    assert api_detail.data["sponsor_name"] is None
    assert api_detail.data["repository_url"] == ""
    assert api_detail.data["final_report_url"] is None
    assert api_detail.data["final_report_available"] is False
    # Warm list cache as well
    assert len(anon_api.get("/api/v1/showcase/").data["results"]) == 1

    # Coordinator revokes is_public=False -> cache invalidates IMMEDIATELY
    set_showcase_permission(
        archive_entry_id=entry.id,
        coordinator=coordinator,
        is_public=False,
        restricted_fields=[],
    )
    assert b"Autonomous Warehouse Fleet" not in client.get(reverse("showcase:list")).content
    assert client.get(reverse("showcase:detail", kwargs={"pk": entry.id})).status_code == 404
    assert anon_api.get("/api/v1/showcase/").data["results"] == []
    assert anon_api.get(f"/api/v1/showcase/{entry.id}/").status_code == 404


@pytest.mark.django_db
def test_non_coordinators_cannot_modify_showcase_permissions(client):
    inst = InstitutionFactory()
    coordinator = UserFactory(institution=inst, role=ROLE_COORDINATOR)
    student = UserFactory(institution=inst, role=ROLE_STUDENT)
    sponsor_user = UserFactory(institution=inst, role=ROLE_SPONSOR, is_external=True)
    Sponsor.objects.create(
        institution=inst, contact_person=sponsor_user, company_name="Acme", industry="Tech"
    )
    team = TeamFactory(institution=inst, leader=student)
    alloc = ProjectAllocationFactory(institution=inst, team=team)
    entry = archive_project(
        allocation_id=alloc.id,
        actor=coordinator,
        abstract="Cloud native observability pipeline with OpenTelemetry collectors.",
    )

    for forbidden in (student, sponsor_user):
        client.force_login(forbidden)
        resp = client.post(
            reverse("archive:permission", kwargs={"pk": entry.id}),
            {"is_public": True},
        )
        assert resp.status_code == 403

        api = APIClient()
        api.force_authenticate(user=forbidden)
        api_resp = api.post(
            f"/api/v1/archive/{entry.id}/set-permission/",
            {"is_public": True, "restricted_fields": []},
            format="json",
        )
        assert api_resp.status_code == 403
