"""Tests for ProblemStatement workflow, faceted search, HTMX, permissions, and API."""

from unittest.mock import patch

import pytest
from django.core.exceptions import PermissionDenied, ValidationError
from django.urls import reverse
from rest_framework.test import APIClient

from apps.accounts.roles import (
    ROLE_COORDINATOR,
    ROLE_EXAMINER,
    ROLE_SPONSOR,
    ROLE_STUDENT,
    ROLE_SUPERVISOR,
)
from apps.accounts.tests.factories import InstitutionFactory, UserFactory
from apps.common.models import AuditLog, Notification
from apps.problems.models import ProblemStatement
from apps.problems.selectors import search_published_problems
from apps.problems.services import (
    approve_problem,
    create_problem,
    mark_problem_allocated,
    publish_problem,
    reject_problem,
    submit_problem,
    update_problem,
)
from apps.problems.tests.factories import ProblemStatementFactory
from apps.sponsors.tests.factories import SponsorFactory


@pytest.mark.django_db
def test_problem_workflow_transitions_and_student_notifications():
    inst = InstitutionFactory()
    faculty = UserFactory(institution=inst, role=ROLE_SUPERVISOR, department="CSE")
    coordinator = UserFactory(institution=inst, role=ROLE_COORDINATOR, department="CSE")
    matching_student = UserFactory(
        institution=inst,
        role=ROLE_STUDENT,
        department="CSE",
        expertise_areas=["Python"],
    )

    problem = create_problem(
        institution=inst,
        submitted_by=faculty,
        data={
            "title": "Automated Traffic Vision",
            "description": "Real-time edge detection using Python and PostgreSQL.",
            "department": "CSE",
            "tags": ["Vision"],
            "required_skills": ["Python"],
            "min_team_size": 2,
            "max_team_size": 4,
            "academic_year": "2026-2027",
        },
    )
    assert problem.status == ProblemStatement.Status.DRAFT

    # Cannot publish directly from draft
    with pytest.raises(ValidationError):
        publish_problem(problem_id=problem.id, actor=coordinator)

    submit_problem(problem_id=problem.id, actor=faculty)
    # Reject loops back to draft with notes
    reject_problem(problem_id=problem.id, actor=coordinator, notes="Clarify dataset source.")
    problem.refresh_from_db()
    assert problem.status == ProblemStatement.Status.DRAFT
    assert "dataset" in problem.curator_notes

    submit_problem(problem_id=problem.id, actor=faculty)
    approve_problem(problem_id=problem.id, actor=coordinator, notes="Looks solid.")
    published = publish_problem(problem_id=problem.id, actor=coordinator)

    assert published.status == ProblemStatement.Status.PUBLISHED
    assert published.published_at is not None
    assert AuditLog.objects.filter(action="problem_published", target_id=problem.id).exists()
    assert Notification.objects.filter(
        recipient=matching_student, event="problem_published"
    ).exists()


@pytest.mark.django_db
def test_unverified_sponsor_blocked_from_submitting_problem():
    inst = InstitutionFactory()
    sponsor = SponsorFactory(institution=inst, is_verified=False)

    problem = create_problem(
        institution=inst,
        submitted_by=sponsor.contact_person,
        data={
            "title": "Industrial IoT Anomaly Detector",
            "description": "Stream telemetry processing.",
            "department": "ECE",
            "min_team_size": 3,
            "max_team_size": 5,
            "academic_year": "2026-2027",
        },
    )
    assert problem.is_sponsored is True
    with pytest.raises(ValidationError):
        submit_problem(problem_id=problem.id, actor=sponsor.contact_person)

    sponsor.is_verified = True
    sponsor.save(update_fields=["is_verified"])
    submitted = submit_problem(problem_id=problem.id, actor=sponsor.contact_person)
    assert submitted.status == ProblemStatement.Status.SUBMITTED


@pytest.mark.django_db
def test_allocated_problem_cannot_be_edited_by_author_and_team_size_validated():
    inst = InstitutionFactory()
    faculty = UserFactory(institution=inst, role=ROLE_SUPERVISOR)
    coordinator = UserFactory(institution=inst, role=ROLE_COORDINATOR)

    with pytest.raises(ValidationError):
        create_problem(
            institution=inst,
            submitted_by=faculty,
            data={
                "title": "Bad Size",
                "description": "Invalid min/max",
                "department": "CSE",
                "min_team_size": 5,
                "max_team_size": 2,
                "academic_year": "2026-2027",
            },
        )

    problem = ProblemStatementFactory(
        institution=inst,
        submitted_by=faculty,
        status=ProblemStatement.Status.PUBLISHED,
    )
    mark_problem_allocated(problem_id=problem.id, institution_id=inst.id)

    with pytest.raises(ValidationError):
        update_problem(problem_id=problem.id, actor=faculty, data={"title": "Tampered"})

    overridden = update_problem(
        problem_id=problem.id,
        actor=coordinator,
        data={"title": "Coordinator Clarified Title"},
        override_reason="Fixed typo after allocation",
    )
    assert overridden.title == "Coordinator Clarified Title"
    assert AuditLog.objects.filter(action="problem_override_updated", target_id=problem.id).exists()


@pytest.mark.django_db
def test_faceted_search_and_htmx_marketplace_view(client):
    inst = InstitutionFactory()
    student = UserFactory(institution=inst, role=ROLE_STUDENT)
    ProblemStatementFactory(
        institution=inst,
        title="Quantum Key Simulator",
        department="Physics",
        required_skills=["Python", "Qiskit"],
        is_sponsored=False,
        status=ProblemStatement.Status.PUBLISHED,
    )
    ProblemStatementFactory(
        institution=inst,
        title="Supply Chain Blockchain Ledger",
        department="CSE",
        required_skills=["Django", "PostgreSQL"],
        is_sponsored=True,
        status=ProblemStatement.Status.PUBLISHED,
    )
    ProblemStatementFactory(
        institution=inst,
        title="Hidden Draft Problem",
        department="CSE",
        status=ProblemStatement.Status.DRAFT,
    )

    assert search_published_problems(institution=inst, q="Blockchain").count() == 1
    assert search_published_problems(institution=inst, department="Physics").count() == 1
    assert search_published_problems(institution=inst, skill="Qiskit").count() == 1
    assert search_published_problems(institution=inst, is_sponsored=True).count() == 1

    client.force_login(student)
    htmx_resp = client.get(
        reverse("problems:list"),
        {"q": "Blockchain"},
        HTTP_HX_REQUEST="true",
    )
    assert htmx_resp.status_code == 200
    assert "problems/partials/_problem_list.html" in [t.name for t in htmx_resp.templates]
    assert "Supply Chain Blockchain Ledger" in htmx_resp.content.decode("utf-8")
    assert "Hidden Draft Problem" not in htmx_resp.content.decode("utf-8")


@pytest.mark.django_db
def test_postgres_search_branch_builds_search_vector_and_trigram():
    """Verifies PostgreSQL FTS + Trigram branch executes cleanly when vendor is postgresql."""
    inst = InstitutionFactory()
    with (
        patch("apps.problems.selectors.connection.vendor", "postgresql"),
        patch("django.contrib.postgres.search.SearchVector") as mock_vec,
        patch("django.contrib.postgres.search.SearchQuery") as mock_query,
        patch("django.contrib.postgres.search.SearchRank") as mock_rank,
        patch("django.contrib.postgres.search.TrigramSimilarity") as mock_trigram,
        patch.object(ProblemStatement.objects, "for_institution") as mock_qs,
    ):
        chain = mock_qs.return_value.select_related.return_value.filter.return_value
        chain.filter.return_value = chain
        chain.annotate.return_value.filter.return_value.order_by.return_value = []

        search_published_problems(institution=inst, q="telemetry", skill="Python")
        mock_vec.assert_called_once()
        mock_query.assert_called_once()
        mock_rank.assert_called_once()
        mock_trigram.assert_called_once()


@pytest.mark.django_db
def test_marketplace_permissions_and_drf_api(client):
    inst_a = InstitutionFactory()
    inst_b = InstitutionFactory()
    student = UserFactory(institution=inst_a, role=ROLE_STUDENT)
    examiner = UserFactory(institution=inst_a, role=ROLE_EXAMINER)
    faculty = UserFactory(institution=inst_a, role=ROLE_SUPERVISOR)
    coordinator = UserFactory(institution=inst_a, role=ROLE_COORDINATOR)
    other_inst_coord = UserFactory(institution=inst_b, role=ROLE_COORDINATOR)

    # Examiner blocked from marketplace; student cannot create problem
    client.force_login(examiner)
    assert client.get(reverse("problems:list")).status_code == 403

    client.force_login(student)
    assert client.get(reverse("problems:create")).status_code == 403

    with pytest.raises(PermissionDenied):
        create_problem(
            institution=inst_a,
            submitted_by=student,
            data={
                "title": "X",
                "description": "Y",
                "department": "CSE",
                "academic_year": "2026-2027",
            },
        )

    # DRF API workflow test
    api = APIClient()
    api.force_authenticate(user=faculty)
    create_resp = api.post(
        "/api/v1/problems/",
        {
            "title": "API Built Problem",
            "description": "Created over DRF API",
            "department": "CSE",
            "tags": ["Web"],
            "required_skills": ["Django"],
            "min_team_size": 2,
            "max_team_size": 4,
            "academic_year": "2026-2027",
        },
        format="json",
    )
    assert create_resp.status_code == 201
    pid = create_resp.json()["id"]

    assert api.post(f"/api/v1/problems/{pid}/submit/").status_code == 200
    # Faculty cannot approve or publish
    assert api.post(f"/api/v1/problems/{pid}/approve/").status_code == 403

    api.force_authenticate(user=coordinator)
    assert api.post(f"/api/v1/problems/{pid}/approve/").status_code == 200
    assert api.post(f"/api/v1/problems/{pid}/publish/").status_code == 200

    # Other institution cannot access
    api.force_authenticate(user=other_inst_coord)
    assert api.get(f"/api/v1/problems/{pid}/").status_code == 404
    assert UserFactory.build(role=ROLE_SPONSOR) is not None


@pytest.mark.django_db
def test_problem_html_views_and_curation_flow(client):
    inst = InstitutionFactory()
    faculty = UserFactory(institution=inst, role=ROLE_SUPERVISOR)
    coordinator = UserFactory(institution=inst, role=ROLE_COORDINATOR)

    client.force_login(faculty)
    assert client.get(reverse("problems:create")).status_code == 200
    create_resp = client.post(
        reverse("problems:create"),
        {
            "title": "Smart Grid Forecaster",
            "description": "Predict load peaks using time-series models.",
            "department": "EEE",
            "tags_input": "Energy, ML",
            "required_skills_input": "Python, Pandas",
            "min_team_size": 2,
            "max_team_size": 4,
            "academic_year": "2026-2027",
        },
    )
    assert create_resp.status_code == 302
    problem = ProblemStatement.objects.get(title="Smart Grid Forecaster")

    assert client.get(reverse("problems:detail", kwargs={"pk": problem.pk})).status_code == 200
    assert client.get(reverse("problems:edit", kwargs={"pk": problem.pk})).status_code == 200
    edit_resp = client.post(
        reverse("problems:edit", kwargs={"pk": problem.pk}),
        {
            "title": "Smart Grid Forecaster v2",
            "description": "Updated description.",
            "department": "EEE",
            "tags_input": "Energy",
            "required_skills_input": "Python",
            "min_team_size": 2,
            "max_team_size": 4,
            "academic_year": "2026-2027",
        },
    )
    assert edit_resp.status_code == 302
    assert (
        client.post(
            reverse("problems:workflow", kwargs={"pk": problem.pk, "action": "submit"})
        ).status_code
        == 302
    )

    client.force_login(coordinator)
    assert client.get(reverse("problems:curation")).status_code == 200
    assert (
        client.post(
            reverse("problems:workflow", kwargs={"pk": problem.pk, "action": "approve"})
        ).status_code
        == 302
    )
    assert (
        client.post(
            reverse("problems:workflow", kwargs={"pk": problem.pk, "action": "publish"})
        ).status_code
        == 302
    )
    problem.refresh_from_db()
    assert problem.status == ProblemStatement.Status.PUBLISHED
