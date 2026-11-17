"""Tests for Phase 7 Analytics Dashboards, Examiner Variance, Exports & Grading Firewall."""

import io
from decimal import Decimal

import pytest
from django.urls import reverse
from django.utils import timezone
from openpyxl import load_workbook
from rest_framework.test import APIClient

from apps.accounts.roles import (
    ROLE_ADMIN,
    ROLE_COORDINATOR,
    ROLE_EXAMINER,
    ROLE_HOD,
    ROLE_SPONSOR,
    ROLE_STUDENT,
    ROLE_SUPERVISOR,
)
from apps.accounts.tests.factories import InstitutionFactory, UserFactory
from apps.allocations.tests.factories import ProjectAllocationFactory
from apps.archive.services import archive_project, set_showcase_permission
from apps.common.models import Notification
from apps.dashboards.selectors import (
    get_department_progress_metrics,
    get_examiner_variance_metrics,
    get_project_outcomes_metrics,
    get_similarity_metrics,
    get_sponsor_financial_metrics,
    get_supervisor_load_metrics,
)
from apps.dashboards.tasks import export_institution_report_task
from apps.evaluations.services import submit_evaluation
from apps.evaluations.tests.factories import RubricFactory, VivaScheduleFactory
from apps.milestones.models import Milestone
from apps.milestones.tests.factories import MilestoneFactory
from apps.problems.models import ProblemStatement
from apps.problems.tests.factories import ProblemStatementFactory
from apps.sponsors.models import PaymentMilestone, Sponsor, SponsorshipAgreement
from apps.teams.tests.factories import TeamFactory


@pytest.mark.django_db
def test_empty_dataset_dashboard_selectors_handle_zero_records_without_errors():
    inst = InstitutionFactory()
    dept = get_department_progress_metrics(institution_id=inst.id)
    assert dept["total_projects"] == 0
    assert dept["completion_rate_pct"] == 0.0

    var = get_examiner_variance_metrics(institution_id=inst.id)
    assert var["total_final_evaluations"] == 0
    assert var["overall_mean_score"] == "0.00"

    sim = get_similarity_metrics(institution_id=inst.id)
    assert sim["flagged_rate_pct"] == 0.0

    fin = get_sponsor_financial_metrics(institution_id=inst.id)
    assert fin["total_committed_amount"] == "0.00"

    assert get_supervisor_load_metrics(institution_id=inst.id) == []
    assert get_project_outcomes_metrics(institution_id=inst.id)["total_archived"] == 0


@pytest.mark.django_db
def test_examiner_variance_access_restriction_and_metrics(client):
    inst = InstitutionFactory()
    coordinator = UserFactory(institution=inst, role=ROLE_COORDINATOR)
    hod = UserFactory(institution=inst, role=ROLE_HOD)
    admin = UserFactory(institution=inst, role=ROLE_ADMIN)
    ex1 = UserFactory(institution=inst, role=ROLE_EXAMINER, username="examiner_one")
    ex2 = UserFactory(institution=inst, role=ROLE_EXAMINER, username="examiner_two")
    supervisor = UserFactory(institution=inst, role=ROLE_SUPERVISOR)
    student = UserFactory(institution=inst, role=ROLE_STUDENT)
    sponsor = UserFactory(institution=inst, role=ROLE_SPONSOR, is_external=True)

    team = TeamFactory(institution=inst, leader=student)
    alloc = ProjectAllocationFactory(institution=inst, team=team, supervisor=supervisor)
    rubric = RubricFactory(institution=inst)
    VivaScheduleFactory(allocation=alloc, examiners=[ex1, ex2])

    submit_evaluation(
        allocation_id=alloc.id,
        examiner=ex1,
        rubric_id=rubric.id,
        scores_dict={"design": "38.00", "impl": "52.00"},  # 90.00
    )
    submit_evaluation(
        allocation_id=alloc.id,
        examiner=ex2,
        rubric_id=rubric.id,
        scores_dict={"design": "24.00", "impl": "46.00"},  # 70.00
    )

    # Authorized roles receive 200 and accurate variance numbers
    for allowed_user in (coordinator, hod, admin):
        client.force_login(allowed_user)
        resp = client.get(reverse("dashboards:examiner_variance"))
        assert resp.status_code == 200
        assert b"80.00" in resp.content

        api = APIClient()
        api.force_authenticate(user=allowed_user)
        api_resp = api.get("/api/v1/dashboards/examiner-variance/")
        assert api_resp.status_code == 200
        assert api_resp.data["overall_mean_score"] == "80.00"
        assert len(api_resp.data["examiners"]) == 2

    # Forbidden roles strictly receive 403 Forbidden
    for forbidden_user in (student, ex1, supervisor, sponsor):
        client.force_login(forbidden_user)
        assert client.get(reverse("dashboards:examiner_variance")).status_code == 403

        api = APIClient()
        api.force_authenticate(user=forbidden_user)
        assert api.get("/api/v1/dashboards/examiner-variance/").status_code == 403


@pytest.mark.django_db
def test_pdf_and_excel_exports_and_grading_firewall_digest(client):
    inst = InstitutionFactory()
    coordinator = UserFactory(institution=inst, role=ROLE_COORDINATOR)
    supervisor = UserFactory(institution=inst, role=ROLE_SUPERVISOR)
    ex1 = UserFactory(institution=inst, role=ROLE_EXAMINER)
    student = UserFactory(institution=inst, role=ROLE_STUDENT)
    sponsor_user = UserFactory(institution=inst, role=ROLE_SPONSOR, is_external=True)

    sponsor = Sponsor.objects.create(
        institution=inst,
        contact_person=sponsor_user,
        company_name="FinTech Partner",
        industry="FinTech",
        is_verified=True,
    )
    problem = ProblemStatementFactory(
        institution=inst,
        sponsor=sponsor,
        submitted_by=sponsor_user,
        department="CSE",
        status=ProblemStatement.Status.ALLOCATED,
    )
    agreement = SponsorshipAgreement.objects.create(
        institution=inst,
        sponsor=sponsor,
        problem_statement=problem,
        ip_terms="Shared academic and industry license.",
        total_amount=Decimal("5000.00"),
        status=SponsorshipAgreement.Status.ACTIVE,
    )
    PaymentMilestone.objects.create(
        institution=inst,
        agreement=agreement,
        title="Tranche 1",
        amount=Decimal("2500.00"),
        due_date="2026-12-01",
        paid_at=timezone.now(),
    )

    team = TeamFactory(institution=inst, leader=student)
    alloc = ProjectAllocationFactory(
        institution=inst, team=team, problem_statement=problem, supervisor=supervisor
    )
    MilestoneFactory(institution=inst, allocation=alloc, status=Milestone.Status.APPROVED)
    rubric = RubricFactory(institution=inst, name="FIREWALL_SECRET_RUBRIC")
    VivaScheduleFactory(allocation=alloc, examiners=[ex1])
    submit_evaluation(
        allocation_id=alloc.id,
        examiner=ex1,
        rubric_id=rubric.id,
        scores_dict={"design": "34.50", "impl": "51.50"},  # 86.00
    )

    entry = archive_project(
        allocation_id=alloc.id,
        actor=coordinator,
        abstract="Distributed ledger settlement verification prototype with tests.",
        outcomes=[{"type": "product", "title": "Settlement Engine", "url": "", "year": 2026}],
    )
    set_showcase_permission(archive_entry_id=entry.id, coordinator=coordinator, is_public=True)

    # Coordinator Evaluation PDF + Excel Workbook
    client.force_login(coordinator)
    assert client.get(reverse("dashboards:department")).status_code == 200
    assert client.get(reverse("dashboards:supervisors")).status_code == 200

    eval_pdf = client.get(reverse("dashboards:export_eval_pdf"))
    assert eval_pdf.status_code == 200
    assert eval_pdf["Content-Type"] == "application/pdf"
    assert eval_pdf.content.startswith(b"%PDF-")

    coord_xlsx = client.get(reverse("dashboards:export_excel"))
    assert coord_xlsx.status_code == 200
    assert coord_xlsx.content.startswith(b"PK\x03\x04")
    wb_coord = load_workbook(io.BytesIO(coord_xlsx.content))
    assert "Department Progress" in wb_coord.sheetnames
    assert "Examiner Variance" in wb_coord.sheetnames

    # External Sponsor: receives 403 on eval PDF & department/supervisor dashboards,
    # gets safe Sponsor Digest PDF & Excel containing ZERO grades/variance
    client.force_login(sponsor_user)
    assert client.get(reverse("dashboards:department")).status_code == 403
    assert client.get(reverse("dashboards:supervisors")).status_code == 403
    assert client.get(reverse("dashboards:export_eval_pdf")).status_code == 403
    assert client.get(reverse("dashboards:sponsors")).status_code == 200

    sponsor_pdf = client.get(reverse("dashboards:export_sponsor_pdf"))
    assert sponsor_pdf.status_code == 200
    assert sponsor_pdf["Content-Type"] == "application/pdf"
    assert sponsor_pdf.content.startswith(b"%PDF-")
    assert b"FIREWALL_SECRET_RUBRIC" not in sponsor_pdf.content
    assert b"86.00" not in sponsor_pdf.content

    sponsor_xlsx = client.get(reverse("dashboards:export_excel"))
    assert sponsor_xlsx.status_code == 200
    wb_sponsor = load_workbook(io.BytesIO(sponsor_xlsx.content))
    assert "Department Progress" in wb_sponsor.sheetnames
    assert "Sponsorship Financials" in wb_sponsor.sheetnames
    assert "Examiner Variance" not in wb_sponsor.sheetnames
    assert "Supervisor Load" not in wb_sponsor.sheetnames

    # Background export task sends ready notification
    task_res = export_institution_report_task(
        institution_id=str(inst.id),
        user_id=str(coordinator.id),
        report_format="excel",
    )
    assert task_res["status"] == "completed"
    assert Notification.objects.filter(recipient=coordinator, event="report_export_ready").exists()

    # OpenAPI Schema endpoint serves 200
    api_schema_resp = client.get("/api/v1/schema/")
    assert api_schema_resp.status_code == 200
