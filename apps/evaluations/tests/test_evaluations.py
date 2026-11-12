"""Tests for Phase 6 Multi-Examiner Evaluation, Moderation, Viva Scheduling & N+1 optimization."""

from datetime import timedelta
from decimal import Decimal

import pytest
from django.core.exceptions import PermissionDenied, ValidationError
from django.core.management import call_command
from django.urls import reverse
from django.utils import timezone
from rest_framework.test import APIClient

from apps.accounts.roles import ROLE_COORDINATOR, ROLE_EXAMINER, ROLE_STUDENT, ROLE_SUPERVISOR
from apps.accounts.tests.factories import InstitutionFactory, UserFactory
from apps.allocations.tests.factories import ProjectAllocationFactory
from apps.common.models import AuditLog, Notification
from apps.evaluations.models import Evaluation, Moderation, Rubric
from apps.evaluations.services import (
    create_rubric,
    get_aggregated_evaluation_summary,
    resolve_moderation,
    schedule_viva,
    submit_evaluation,
)
from apps.evaluations.tests.factories import RubricFactory, VivaScheduleFactory
from apps.teams.tests.factories import TeamFactory


@pytest.mark.django_db
def test_rubric_decimal_validation_and_final_lock_enforced():
    inst = InstitutionFactory()
    coordinator = UserFactory(institution=inst, role=ROLE_COORDINATOR)
    supervisor = UserFactory(institution=inst, role=ROLE_SUPERVISOR)
    examiner = UserFactory(institution=inst, role=ROLE_EXAMINER)
    alloc = ProjectAllocationFactory(institution=inst, supervisor=supervisor)
    VivaScheduleFactory(allocation=alloc, examiners=[examiner])

    rubric = create_rubric(
        actor=coordinator,
        name="CSE Final Rubric",
        programme="B.Tech CSE",
        criteria=[
            {"key": "design", "name": "Design", "max_score": "40.00", "weight": "0.40"},
            {"key": "impl", "name": "Implementation", "max_score": "60.00", "weight": "0.60"},
        ],
    )
    assert rubric.total_max_score == Decimal("100.00")

    # Out-of-bounds score (> criterion max_score) rejected
    with pytest.raises(ValidationError, match="between 0.00 and 40.00"):
        submit_evaluation(
            allocation_id=alloc.id,
            examiner=examiner,
            rubric_id=rubric.id,
            scores_dict={"design": "40.50", "impl": "50.00"},
        )

    # Negative score rejected
    with pytest.raises(ValidationError, match="between 0.00 and 40.00"):
        submit_evaluation(
            allocation_id=alloc.id,
            examiner=examiner,
            rubric_id=rubric.id,
            scores_dict={"design": "-1.00", "impl": "50.00"},
        )

    # Non-numeric score rejected
    with pytest.raises(ValidationError, match="Invalid decimal"):
        submit_evaluation(
            allocation_id=alloc.id,
            examiner=examiner,
            rubric_id=rubric.id,
            scores_dict={"design": "abc", "impl": "50.00"},
        )

    # Draft save succeeds, can be updated and finalized once
    draft = submit_evaluation(
        allocation_id=alloc.id,
        examiner=examiner,
        rubric_id=rubric.id,
        scores_dict={"design": "30.00", "impl": "45.00"},
        comments="Draft notes",
        is_final=False,
    )
    assert draft.is_final is False
    assert draft.total_score == Decimal("75.00")

    finalized = submit_evaluation(
        allocation_id=alloc.id,
        examiner=examiner,
        rubric_id=rubric.id,
        scores_dict={"design": "35.25", "impl": "50.75"},
        comments="Strong implementation",
        is_final=True,
    )
    assert finalized.id == draft.id
    assert finalized.total_score == Decimal("86.00")
    assert finalized.is_final is True

    # Modifying a finalized evaluation is strictly blocked
    with pytest.raises(ValidationError, match="locked"):
        submit_evaluation(
            allocation_id=alloc.id,
            examiner=examiner,
            rubric_id=rubric.id,
            scores_dict={"design": "38.00", "impl": "55.00"},
            is_final=True,
        )


@pytest.mark.django_db
def test_divergence_threshold_boundary_and_moderation_resolution():
    inst = InstitutionFactory()
    coordinator = UserFactory(institution=inst, role=ROLE_COORDINATOR)
    supervisor = UserFactory(institution=inst, role=ROLE_SUPERVISOR)
    ex1 = UserFactory(institution=inst, role=ROLE_EXAMINER)
    ex2 = UserFactory(institution=inst, role=ROLE_EXAMINER)

    rubric = RubricFactory(institution=inst, divergence_threshold_pct=Decimal("15.00"))

    # Case 1: Exactly 15.00% divergence (80.00 vs 65.00) must NOT trigger moderation
    alloc_equal = ProjectAllocationFactory(institution=inst, supervisor=supervisor)
    VivaScheduleFactory(allocation=alloc_equal, examiners=[ex1, ex2])
    submit_evaluation(
        allocation_id=alloc_equal.id,
        examiner=ex1,
        rubric_id=rubric.id,
        scores_dict={"design": "35.00", "impl": "45.00"},  # 80.00
    )
    submit_evaluation(
        allocation_id=alloc_equal.id,
        examiner=ex2,
        rubric_id=rubric.id,
        scores_dict={"design": "25.00", "impl": "40.00"},  # 65.00 -> spread 15.00%
    )
    assert not Moderation.objects.filter(allocation=alloc_equal).exists()

    # Case 2: 23.00% divergence (88.00 vs 65.00) MUST trigger moderation & notify Coordinator
    alloc_div = ProjectAllocationFactory(institution=inst, supervisor=supervisor)
    VivaScheduleFactory(allocation=alloc_div, examiners=[ex1, ex2])
    submit_evaluation(
        allocation_id=alloc_div.id,
        examiner=ex1,
        rubric_id=rubric.id,
        scores_dict={"design": "38.00", "impl": "50.00"},  # 88.00
    )
    submit_evaluation(
        allocation_id=alloc_div.id,
        examiner=ex2,
        rubric_id=rubric.id,
        scores_dict={"design": "25.00", "impl": "40.00"},  # 65.00 -> 23.00%
    )
    mod = Moderation.objects.get(allocation=alloc_div, rubric=rubric)
    assert mod.status == Moderation.Status.PENDING
    assert mod.divergence_percentage == Decimal("23.00")
    assert Notification.objects.filter(recipient=coordinator, event="moderation_triggered").exists()

    # Summary reports awaiting_moderation before resolution
    pre_summary = get_aggregated_evaluation_summary(
        allocation_id=alloc_div.id,
        institution_id=inst.id,
        user=coordinator,
    )
    assert pre_summary["status"] == "awaiting_moderation"
    assert pre_summary["final_score"] is None

    # Coordinator resolves moderation with AuditLog
    resolved = resolve_moderation(
        moderation_id=mod.id,
        moderator=coordinator,
        moderated_score=Decimal("78.50"),
        resolution="Reviewed live demo and reconciled rubric interpretation.",
    )
    assert resolved.status == Moderation.Status.RESOLVED
    assert resolved.moderated_score == Decimal("78.50")
    assert AuditLog.objects.filter(action="moderation_resolved", target_id=str(mod.id)).exists()

    post_summary = get_aggregated_evaluation_summary(
        allocation_id=alloc_div.id,
        institution_id=inst.id,
        user=coordinator,
    )
    assert post_summary["status"] == "finalized"
    assert post_summary["final_score"] == "78.50"
    assert post_summary["moderated"] is True


@pytest.mark.django_db
def test_examiner_isolation_coi_guard_and_viva_ics_export(client):
    inst = InstitutionFactory()
    coordinator = UserFactory(institution=inst, role=ROLE_COORDINATOR)
    supervisor = UserFactory(institution=inst, role=ROLE_SUPERVISOR)
    # Give supervisor an examiner role as well to verify COI protection
    from apps.accounts.services import assign_role

    assign_role(user=supervisor, role_name=ROLE_EXAMINER)

    examiner_a = UserFactory(institution=inst, role=ROLE_EXAMINER)
    examiner_b = UserFactory(institution=inst, role=ROLE_EXAMINER)
    student = UserFactory(institution=inst, role=ROLE_STUDENT)
    team = TeamFactory(institution=inst, leader=student)
    alloc = ProjectAllocationFactory(institution=inst, team=team, supervisor=supervisor)
    rubric = RubricFactory(institution=inst)

    # Conflict of Interest guard blocks assigning project's own supervisor as examiner
    with pytest.raises(ValidationError, match="conflict of interest"):
        schedule_viva(
            actor=coordinator,
            allocation_id=alloc.id,
            scheduled_at=timezone.now() + timedelta(days=2),
            venue="Room 301",
            examiner_ids=[supervisor.id],
        )

    viva = schedule_viva(
        actor=coordinator,
        allocation_id=alloc.id,
        scheduled_at=timezone.now() + timedelta(days=2),
        venue="Room 301",
        examiner_ids=[examiner_a.id],
    )

    # Examiner B (unassigned) cannot submit evaluation via service, UI, or DRF API
    with pytest.raises(PermissionDenied):
        submit_evaluation(
            allocation_id=alloc.id,
            examiner=examiner_b,
            rubric_id=rubric.id,
            scores_dict={"design": "30.00", "impl": "40.00"},
        )

    client.force_login(examiner_b)
    resp_post = client.post(
        reverse("evaluations:submit_score", kwargs={"allocation_id": alloc.id}),
        {"rubric_id": str(rubric.id), "score_design": "30", "score_impl": "40"},
    )
    assert resp_post.status_code == 403

    api_b = APIClient()
    api_b.force_authenticate(user=examiner_b)
    resp_api = api_b.post(
        "/api/v1/evaluations/scores/",
        {
            "allocation_id": str(alloc.id),
            "rubric_id": str(rubric.id),
            "scores": {"design": "30", "impl": "40"},
        },
        format="json",
    )
    assert resp_api.status_code == 403

    # Examiner A can download .ics and submit HTMX inline score
    client.force_login(examiner_a)
    ics_resp = client.get(reverse("evaluations:viva_ics", kwargs={"pk": viva.id}))
    assert ics_resp.status_code == 200
    assert "text/calendar" in ics_resp["Content-Type"]
    assert b"BEGIN:VCALENDAR" in ics_resp.content
    assert b"BEGIN:VEVENT" in ics_resp.content

    htmx_resp = client.post(
        reverse("evaluations:submit_score", kwargs={"allocation_id": alloc.id}),
        {
            "rubric_id": str(rubric.id),
            "score_design": "36.00",
            "score_impl": "52.00",
            "comments": "Well structured demo.",
            "is_final": "true",
            "advance_next": "1",
        },
        HTTP_HX_REQUEST="true",
    )
    assert htmx_resp.status_code == 200
    assert b"88.00" in htmx_resp.content
    assert Evaluation.objects.filter(allocation=alloc, examiner=examiner_a, is_final=True).exists()


@pytest.mark.django_db
def test_examiner_20_project_queue_query_count_is_bounded(client):
    from django.db import connection
    from django.test.utils import CaptureQueriesContext

    inst = InstitutionFactory()
    supervisor = UserFactory(institution=inst, role=ROLE_SUPERVISOR)
    examiner = UserFactory(institution=inst, role=ROLE_EXAMINER)
    rubric = RubricFactory(institution=inst)

    # Measure with 1 assigned project
    alloc0 = ProjectAllocationFactory(institution=inst, supervisor=supervisor)
    VivaScheduleFactory(allocation=alloc0, examiners=[examiner])
    submit_evaluation(
        allocation_id=alloc0.id,
        examiner=examiner,
        rubric_id=rubric.id,
        scores_dict={"design": "32.00", "impl": "48.00"},
    )
    client.force_login(examiner)
    with CaptureQueriesContext(connection) as ctx_1:
        resp_1 = client.get(reverse("evaluations:examiner_queue"))
    assert resp_1.status_code == 200

    # Add 19 more projects (20 total) and confirm query count remains O(1) (no N+1)
    for idx in range(1, 20):
        alloc = ProjectAllocationFactory(institution=inst, supervisor=supervisor)
        VivaScheduleFactory(allocation=alloc, examiners=[examiner])
        if idx % 2 == 0:
            submit_evaluation(
                allocation_id=alloc.id,
                examiner=examiner,
                rubric_id=rubric.id,
                scores_dict={"design": "32.00", "impl": "48.00"},
            )

    with CaptureQueriesContext(connection) as ctx_20:
        resp_20 = client.get(reverse("evaluations:examiner_queue"))
    assert resp_20.status_code == 200
    assert b"80.00" in resp_20.content
    assert len(ctx_20) <= 20
    assert len(ctx_20) == len(ctx_1)


@pytest.mark.django_db
def test_coordinator_ui_and_api_rubric_viva_and_moderation_workflows(client):
    inst = InstitutionFactory()
    coordinator = UserFactory(institution=inst, role=ROLE_COORDINATOR)
    supervisor = UserFactory(institution=inst, role=ROLE_SUPERVISOR)
    ex1 = UserFactory(institution=inst, role=ROLE_EXAMINER)
    ex2 = UserFactory(institution=inst, role=ROLE_EXAMINER)
    student = UserFactory(institution=inst, role=ROLE_STUDENT)
    team = TeamFactory(institution=inst, leader=student)
    alloc = ProjectAllocationFactory(institution=inst, team=team, supervisor=supervisor)

    client.force_login(coordinator)
    # Rubric Builder UI GET & POST
    assert client.get(reverse("evaluations:rubrics")).status_code == 200
    rubric_post = client.post(
        reverse("evaluations:rubrics"),
        {
            "name": "UI Rubric",
            "programme": "B.Tech CSE",
            "divergence_threshold_pct": "15.00",
            "criteria_json": (
                '[{"key": "design", "name": "Design", "max_score": "40.00", "weight": "0.40"}, '
                '{"key": "impl", "name": "Impl", "max_score": "60.00", "weight": "0.60"}]'
            ),
        },
    )
    assert rubric_post.status_code == 302
    rubric = Rubric.objects.get(institution=inst, name="UI Rubric")

    # Viva Scheduler UI GET & POST
    assert client.get(reverse("evaluations:vivas")).status_code == 200
    viva_post = client.post(
        reverse("evaluations:vivas"),
        {
            "allocation_id": str(alloc.id),
            "scheduled_at": (timezone.now() + timedelta(days=4)).strftime("%Y-%m-%d %H:%M:%S"),
            "venue": "Main Auditorium",
            "examiner_ids": [str(ex1.id), str(ex2.id)],
            "notes": "Bring prototype.",
        },
    )
    assert viva_post.status_code == 302

    # Trigger divergence > 15% and resolve via Moderation Queue UI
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
        scores_dict={"design": "20.00", "impl": "35.00"},
    )
    mod = Moderation.objects.get(allocation=alloc, rubric=rubric)
    assert client.get(reverse("evaluations:moderation_queue")).status_code == 200
    mod_post = client.post(
        reverse("evaluations:resolve_moderation", kwargs={"pk": mod.id}),
        {"moderated_score": "76.00", "resolution": "Panel consensus reconciliation."},
    )
    assert mod_post.status_code == 302
    mod.refresh_from_db()
    assert mod.status == Moderation.Status.RESOLVED

    # DRF API list/create/summary endpoints for Coordinator & Student
    api = APIClient()
    api.force_authenticate(user=coordinator)
    assert api.get("/api/v1/evaluations/rubrics/").status_code == 200
    assert api.get("/api/v1/evaluations/vivas/").status_code == 200
    assert api.get("/api/v1/evaluations/scores/").status_code == 200
    assert api.get("/api/v1/evaluations/moderations/").status_code == 200
    viva = alloc.viva_schedules.first()
    assert api.get(f"/api/v1/evaluations/vivas/{viva.id}/ics/").status_code == 200
    summary = api.get(f"/api/v1/evaluations/summary/{alloc.id}/")
    assert summary.status_code == 200
    assert summary.data["final_score"] == "76.00"
    assert len(summary.data["individual_scores"]) == 2

    # Student can see own Viva schedule & finalized aggregated score without examiner identities
    client.force_login(student)
    assert client.get(reverse("evaluations:vivas")).status_code == 200
    assert client.get(reverse("evaluations:viva_ics", kwargs={"pk": viva.id})).status_code == 200
    api_stu = APIClient()
    api_stu.force_authenticate(user=student)
    stu_summary = api_stu.get(f"/api/v1/evaluations/summary/{alloc.id}/")
    assert stu_summary.status_code == 200
    assert stu_summary.data["final_score"] == "76.00"
    assert "individual_scores" not in stu_summary.data


@pytest.mark.django_db
def test_seed_data_seeds_at_least_two_programme_rubrics_idempotently():
    call_command("seed_data")
    call_command("seed_data")
    assert Rubric.objects.values("programme").distinct().count() >= 2
