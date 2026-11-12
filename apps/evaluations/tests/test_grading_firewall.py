"""Exhaustive Grading Firewall Negative Tests: Sponsors must NEVER access evaluations or grades."""

from decimal import Decimal

import pytest
from django.core.exceptions import PermissionDenied
from django.urls import reverse
from rest_framework.test import APIClient

from apps.accounts.roles import (
    ROLE_COORDINATOR,
    ROLE_EXAMINER,
    ROLE_SPONSOR,
    ROLE_STUDENT,
    ROLE_SUPERVISOR,
)
from apps.accounts.services import assign_role
from apps.accounts.tests.factories import InstitutionFactory, UserFactory
from apps.allocations.tests.factories import ProjectAllocationFactory
from apps.evaluations.models import Moderation
from apps.evaluations.selectors import (
    get_examiner_scoring_queue,
    get_visible_evaluations_for_user,
    get_visible_moderations_for_user,
    get_visible_rubrics_for_user,
    get_visible_vivas_for_user,
)
from apps.evaluations.services import (
    get_aggregated_evaluation_summary,
    resolve_moderation,
    submit_evaluation,
)
from apps.evaluations.tests.factories import RubricFactory, VivaScheduleFactory
from apps.milestones.tests.factories import MilestoneFactory
from apps.problems.models import ProblemStatement
from apps.problems.tests.factories import ProblemStatementFactory
from apps.sponsors.models import Sponsor
from apps.teams.tests.factories import TeamFactory


@pytest.mark.django_db
def test_grading_firewall_blocks_all_sponsors_across_every_html_htmx_and_api_route(client):
    inst = InstitutionFactory()
    coordinator = UserFactory(institution=inst, role=ROLE_COORDINATOR)
    supervisor = UserFactory(institution=inst, role=ROLE_SUPERVISOR)
    ex1 = UserFactory(institution=inst, role=ROLE_EXAMINER)
    ex2 = UserFactory(institution=inst, role=ROLE_EXAMINER)
    student = UserFactory(institution=inst, role=ROLE_STUDENT)

    # Verified sponsor who OWNS the sponsored problem statement (strongest adversarial case)
    sponsor_owner = UserFactory(institution=inst, role=ROLE_SPONSOR, is_external=True)
    sponsor_rec = Sponsor.objects.create(
        institution=inst,
        contact_person=sponsor_owner,
        company_name="Firewall Sponsor Corp",
        industry="FinTech",
        is_verified=True,
        verified_by=coordinator,
    )
    # Dual-flagged account: is_external=False yet holding Sponsor role / profile
    sponsor_stealth = UserFactory(institution=inst, is_external=False)
    assign_role(user=sponsor_stealth, role_name=ROLE_SPONSOR)
    Sponsor.objects.create(
        institution=inst,
        contact_person=sponsor_stealth,
        company_name="Stealth Sponsor LLC",
        industry="Cloud",
        is_verified=True,
    )

    problem = ProblemStatementFactory(
        institution=inst,
        sponsor=sponsor_rec,
        submitted_by=sponsor_owner,
        status=ProblemStatement.Status.ALLOCATED,
    )
    team = TeamFactory(institution=inst, leader=student)
    alloc = ProjectAllocationFactory(
        institution=inst,
        team=team,
        problem_statement=problem,
        supervisor=supervisor,
    )
    MilestoneFactory(institution=inst, allocation=alloc, title="Architecture Review")

    rubric = RubricFactory(institution=inst, name="SECRET_RUBRIC_999")
    viva = VivaScheduleFactory(allocation=alloc, examiners=[ex1, ex2])

    ev1 = submit_evaluation(
        allocation_id=alloc.id,
        examiner=ex1,
        rubric_id=rubric.id,
        scores_dict={"design": "38.00", "impl": "54.00"},
        comments="EXAMINER_CONFIDENTIAL_HIGH_92",
    )
    submit_evaluation(
        allocation_id=alloc.id,
        examiner=ex2,
        rubric_id=rubric.id,
        scores_dict={"design": "22.00", "impl": "33.00"},
        comments="EXAMINER_CONFIDENTIAL_LOW_55",
    )
    moderation = Moderation.objects.get(allocation=alloc, rubric=rubric)

    html_get_routes = [
        reverse("evaluations:examiner_queue"),
        reverse("evaluations:rubrics"),
        reverse("evaluations:vivas"),
        reverse("evaluations:viva_ics", kwargs={"pk": viva.id}),
        reverse("evaluations:moderation_queue"),
    ]
    html_post_routes = [
        (
            reverse("evaluations:submit_score", kwargs={"allocation_id": alloc.id}),
            {"rubric_id": str(rubric.id), "score_design": "10", "score_impl": "10"},
        ),
        (
            reverse("evaluations:rubrics"),
            {"name": "Hack", "programme": "CSE", "divergence_threshold_pct": "15.00"},
        ),
        (
            reverse("evaluations:vivas"),
            {"allocation_id": str(alloc.id), "venue": "Room X"},
        ),
        (
            reverse("evaluations:resolve_moderation", kwargs={"pk": moderation.id}),
            {"moderated_score": "75.00", "resolution": "Attempted sponsor override"},
        ),
    ]
    api_get_routes = [
        "/api/v1/evaluations/rubrics/",
        f"/api/v1/evaluations/rubrics/{rubric.id}/",
        "/api/v1/evaluations/vivas/",
        f"/api/v1/evaluations/vivas/{viva.id}/",
        f"/api/v1/evaluations/vivas/{viva.id}/ics/",
        "/api/v1/evaluations/scores/",
        f"/api/v1/evaluations/scores/{ev1.id}/",
        "/api/v1/evaluations/moderations/",
        f"/api/v1/evaluations/moderations/{moderation.id}/",
        f"/api/v1/evaluations/summary/{alloc.id}/",
    ]
    api_post_routes = [
        (
            "/api/v1/evaluations/rubrics/",
            {"name": "Hack", "programme": "CSE", "criteria": []},
        ),
        (
            "/api/v1/evaluations/vivas/",
            {"allocation": str(alloc.id), "venue": "Hack"},
        ),
        (
            "/api/v1/evaluations/scores/",
            {"allocation_id": str(alloc.id), "rubric_id": str(rubric.id), "scores": {}},
        ),
        (
            f"/api/v1/evaluations/moderations/{moderation.id}/resolve/",
            {"moderated_score": "99.00", "resolution": "Sponsor override"},
        ),
    ]

    for sponsor_user in (sponsor_owner, sponsor_stealth):
        # Layer 2 selector checks
        assert get_visible_rubrics_for_user(sponsor_user).count() == 0
        assert get_visible_vivas_for_user(sponsor_user).count() == 0
        assert get_visible_evaluations_for_user(sponsor_user).count() == 0
        assert get_visible_moderations_for_user(sponsor_user).count() == 0
        assert get_examiner_scoring_queue(sponsor_user).count() == 0

        with pytest.raises(PermissionDenied):
            get_aggregated_evaluation_summary(
                allocation_id=alloc.id, institution_id=inst.id, user=sponsor_user
            )
        with pytest.raises(PermissionDenied):
            resolve_moderation(
                moderation_id=moderation.id,
                moderator=sponsor_user,
                moderated_score=Decimal("80.00"),
                resolution="Sponsor attempt",
            )

        # Layer 1 HTML & HTMX checks
        client.force_login(sponsor_user)
        for url in html_get_routes:
            assert client.get(url).status_code == 403, f"Expected 403 GET {url}"
            assert client.get(url, HTTP_HX_REQUEST="true").status_code == 403, (
                f"Expected 403 HTMX GET {url}"
            )

        for url, payload in html_post_routes:
            assert client.post(url, payload).status_code == 403, f"Expected 403 POST {url}"
            assert client.post(url, payload, HTTP_HX_REQUEST="true").status_code == 403, (
                f"Expected 403 HTMX POST {url}"
            )

        # Layer 1 DRF API checks
        api = APIClient()
        api.force_authenticate(user=sponsor_user)
        for url in api_get_routes:
            assert api.get(url).status_code == 403, f"Expected 403 API GET {url}"
        for url, payload in api_post_routes:
            assert api.post(url, payload, format="json").status_code == 403, (
                f"Expected 403 API POST {url}"
            )

    # Verify sponsor-accessible project pages load cleanly AND leak zero evaluation data
    client.force_login(sponsor_owner)
    for shared_url in (
        reverse("sponsors:portal"),
        reverse("milestones:board"),
        reverse("problems:detail", kwargs={"pk": problem.id}),
    ):
        resp = client.get(shared_url)
        assert resp.status_code == 200
        body = resp.content.decode("utf-8", errors="ignore")
        assert "SECRET_RUBRIC_999" not in body
        assert "EXAMINER_CONFIDENTIAL_HIGH_92" not in body
        assert "EXAMINER_CONFIDENTIAL_LOW_55" not in body
        assert "moderated_score" not in body.lower()


@pytest.mark.django_db
def test_student_blocked_from_examiner_rubric_and_moderation_routes(client):
    inst = InstitutionFactory()
    supervisor = UserFactory(institution=inst, role=ROLE_SUPERVISOR)
    ex1 = UserFactory(institution=inst, role=ROLE_EXAMINER)
    ex2 = UserFactory(institution=inst, role=ROLE_EXAMINER)
    student = UserFactory(institution=inst, role=ROLE_STUDENT)
    team = TeamFactory(institution=inst, leader=student)
    alloc = ProjectAllocationFactory(institution=inst, team=team, supervisor=supervisor)
    rubric = RubricFactory(institution=inst)
    VivaScheduleFactory(allocation=alloc, examiners=[ex1, ex2])

    submit_evaluation(
        allocation_id=alloc.id,
        examiner=ex1,
        rubric_id=rubric.id,
        scores_dict={"design": "38.00", "impl": "54.00"},
    )
    submit_evaluation(
        allocation_id=alloc.id,
        examiner=ex2,
        rubric_id=rubric.id,
        scores_dict={"design": "20.00", "impl": "30.00"},
    )
    moderation = Moderation.objects.get(allocation=alloc, rubric=rubric)

    client.force_login(student)
    assert client.get(reverse("evaluations:examiner_queue")).status_code == 403
    assert client.get(reverse("evaluations:rubrics")).status_code == 403
    assert client.get(reverse("evaluations:moderation_queue")).status_code == 403
    assert (
        client.post(
            reverse("evaluations:resolve_moderation", kwargs={"pk": moderation.id}),
            {"moderated_score": "99", "resolution": "x"},
        ).status_code
        == 403
    )

    api = APIClient()
    api.force_authenticate(user=student)
    assert api.get("/api/v1/evaluations/scores/").status_code == 403
    assert api.get("/api/v1/evaluations/moderations/").status_code == 403
    # While awaiting moderation, student summary hides unmoderated dispute details & scores
    sum_resp = api.get(f"/api/v1/evaluations/summary/{alloc.id}/")
    assert sum_resp.status_code == 200
    assert sum_resp.data["status"] == "awaiting_moderation"
    assert sum_resp.data["final_score"] is None
    assert "individual_scores" not in sum_resp.data
