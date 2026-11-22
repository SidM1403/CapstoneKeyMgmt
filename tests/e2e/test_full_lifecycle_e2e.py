"""End-to-end tests covering all 8 P16 capstone lifecycle acceptance journeys."""

from datetime import date, timedelta
from decimal import Decimal

import pytest
from django.core.cache import cache
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import override_settings
from django.urls import reverse
from django.utils import timezone
from rest_framework.test import APIClient

from apps.accounts.roles import (
    ROLE_COORDINATOR,
    ROLE_EXAMINER,
    ROLE_SPONSOR,
    ROLE_STUDENT,
    ROLE_SUPERVISOR,
)
from apps.accounts.tests.factories import InstitutionFactory, UserFactory
from apps.allocations.models import ProjectAllocation
from apps.archive.models import ArchiveEntry
from apps.common.models import AuditLog
from apps.evaluations.models import Evaluation, Moderation, VivaSchedule
from apps.milestones.models import Deliverable, DeliverableVersion, Milestone
from apps.problems.models import ProblemStatement
from apps.similarity.models import SimilarityReport
from apps.sponsors.models import PaymentMilestone, Sponsor, SponsorshipAgreement
from apps.teams.models import Team, TeamInvitation

pytestmark = [pytest.mark.django_db, pytest.mark.e2e]


@override_settings(CELERY_TASK_ALWAYS_EAGER=True)
def test_full_p16_capstone_lifecycle_eight_journeys(client, django_capture_on_commit_callbacks):
    """Execute all 8 acceptance journeys end-to-end across HTTP views, services, and APIs."""
    cache.clear()
    inst = InstitutionFactory(slug="tu-e2e", name="E2E Institute of Technology")

    coordinator = UserFactory(institution=inst, role=ROLE_COORDINATOR, username="e2e_coord")
    supervisor = UserFactory(institution=inst, role=ROLE_SUPERVISOR, username="e2e_sup")
    examiner1 = UserFactory(institution=inst, role=ROLE_EXAMINER, username="e2e_exam1")
    examiner2 = UserFactory(institution=inst, role=ROLE_EXAMINER, username="e2e_exam2")
    leader = UserFactory(institution=inst, role=ROLE_STUDENT, username="e2e_stu1")
    teammate = UserFactory(institution=inst, role=ROLE_STUDENT, username="e2e_stu2")
    other_stu = UserFactory(institution=inst, role=ROLE_STUDENT, username="e2e_stu3")
    sponsor_user = UserFactory(
        institution=inst, role=ROLE_SPONSOR, is_external=True, username="e2e_sponsor"
    )

    # ------------------------------------------------------------------
    # Journey 8 (part A) & Journey 1: Sponsor onboarding -> verification -> Problem publish
    # ------------------------------------------------------------------
    client.force_login(sponsor_user)
    resp = client.post(
        reverse("sponsors:onboard"),
        {
            "company_name": "E2E Robotics Labs",
            "industry": "Autonomous Systems",
            "website": "https://robotics.example.com",
            "tax_or_registration_id": "GSTIN-E2E-7788",
        },
    )
    assert resp.status_code == 302
    sponsor = Sponsor.objects.get(contact_person=sponsor_user)
    assert sponsor.is_verified is False

    client.force_login(coordinator)
    resp = client.post(reverse("sponsors:verify", kwargs={"pk": sponsor.id}), {"approve": "true"})
    assert resp.status_code == 302
    sponsor.refresh_from_db()
    assert sponsor.is_verified is True

    client.force_login(supervisor)
    resp = client.post(
        reverse("problems:create"),
        {
            "title": "Edge Vision Traffic Optimizer",
            "description": "Real-time traffic junction scheduling using camera telemetry.",
            "department": "CSE",
            "min_team_size": 2,
            "max_team_size": 4,
            "academic_year": "2026-27",
            "tags_input": "CV, EdgeAI",
            "required_skills_input": "Python, Django",
        },
    )
    assert resp.status_code == 302
    problem = ProblemStatement.objects.get(title="Edge Vision Traffic Optimizer")
    problem.sponsor = sponsor
    problem.is_sponsored = True
    problem.save(update_fields=["sponsor", "is_sponsored"])

    assert (
        client.post(
            reverse("problems:workflow", kwargs={"pk": problem.id, "action": "submit"})
        ).status_code
        == 302
    )
    client.force_login(coordinator)
    assert (
        client.post(
            reverse("problems:workflow", kwargs={"pk": problem.id, "action": "approve"})
        ).status_code
        == 302
    )
    assert (
        client.post(
            reverse("problems:workflow", kwargs={"pk": problem.id, "action": "publish"})
        ).status_code
        == 302
    )
    problem.refresh_from_db()
    assert problem.status == ProblemStatement.Status.PUBLISHED

    # Journey 8 (part B): Sponsorship Agreement + Payment Milestone -> Paid
    pdf_agreement = SimpleUploadedFile(
        "sponsorship.pdf",
        b"%PDF-1.4\n1 0 obj << /Type /Catalog >> endobj\n%%EOF\n",
        content_type="application/pdf",
    )
    client.force_login(coordinator)
    resp = client.post(
        reverse("sponsors:agreement_create"),
        {
            "problem_statement": str(problem.id),
            "ip_terms": "Joint academic-industry non-exclusive research license",
            "total_amount": "150000.00",
            "status": SponsorshipAgreement.Status.ACTIVE,
            "agreement_document": pdf_agreement,
        },
    )
    assert resp.status_code == 302
    agreement = SponsorshipAgreement.objects.get(problem_statement=problem)

    resp = client.post(
        reverse("sponsors:milestone_create", kwargs={"agreement_id": agreement.id}),
        {
            "title": "Initial Prototype Grant",
            "amount": "75000.00",
            "due_date": (date.today() + timedelta(days=30)).isoformat(),
            "reference_note": "Tranche 1",
        },
    )
    assert resp.status_code == 302
    payment = PaymentMilestone.objects.get(agreement=agreement)
    assert (
        client.post(reverse("sponsors:milestone_paid", kwargs={"pk": payment.id})).status_code
        == 302
    )
    payment.refresh_from_db()
    assert payment.is_paid is True

    # ------------------------------------------------------------------
    # Journey 2: Team Formation, Invite, Accept, Lock & Ranked Preferences
    # ------------------------------------------------------------------
    client.force_login(leader)
    resp = client.post(
        reverse("teams:create"),
        {"name": "Team Visionary", "academic_year": "2026-27"},
    )
    assert resp.status_code == 302
    team = Team.objects.get(name="Team Visionary")

    resp = client.post(
        reverse("teams:invite", kwargs={"pk": team.id}),
        {"invitee_id": str(teammate.id)},
    )
    assert resp.status_code == 302
    invitation = TeamInvitation.objects.get(team=team, invitee=teammate)

    client.force_login(teammate)
    resp = client.post(
        reverse("teams:respond", kwargs={"pk": invitation.id}),
        {"action": "accept"},
    )
    assert resp.status_code == 302

    client.force_login(leader)
    resp = client.post(
        reverse("allocations:preferences"),
        {f"rank_{problem.id}": "1"},
    )
    assert resp.status_code == 302

    # ------------------------------------------------------------------
    # Journey 3: Dry-run & Commit Allocation (commits automatically lock team)
    # ------------------------------------------------------------------
    client.force_login(coordinator)
    dry_resp = client.post(
        reverse("allocations:console"),
        {
            "academic_year": "2026-27",
            "dry_run": "on",
            "allow_unranked_fallback": "on",
        },
    )
    assert dry_resp.status_code == 200
    assert not ProjectAllocation.objects.filter(team=team).exists()

    commit_resp = client.post(
        reverse("allocations:console"),
        {
            "academic_year": "2026-27",
            "allow_unranked_fallback": "on",
        },
    )
    assert commit_resp.status_code == 200
    assert commit_resp.context["report"] is not None, commit_resp.context["form"].errors
    assert commit_resp.context["report"].assigned_count == 1, commit_resp.context["report"]
    team.refresh_from_db()
    assert team.status == Team.Status.LOCKED
    alloc = ProjectAllocation.objects.get(team=team, problem_statement=problem)
    alloc.supervisor = supervisor
    alloc.save(update_fields=["supervisor"])
    assert AuditLog.objects.filter(action="allocation_run_committed").exists()

    # ------------------------------------------------------------------
    # Journey 4: Milestone Creation, Deliverable Upload & Similarity Pipeline
    # ------------------------------------------------------------------
    resp = client.post(
        reverse("milestones:create"),
        {
            "allocation_id": str(alloc.id),
            "title": "Design Specification",
            "description": "Architecture & traffic detector design doc.",
            "due_date": (date.today() + timedelta(days=14)).isoformat(),
            "deliverable_title": "DesignReport.txt",
            "deliverable_type": Deliverable.DeliverableType.DOCUMENT,
        },
    )
    assert resp.status_code == 302
    milestone = Milestone.objects.get(allocation=alloc, title="Design Specification")
    deliverable = milestone.deliverables.first()

    # Create a baseline peer team deliverable with shared corpus text to test similarity detection
    other_team = Team.objects.create(
        institution=inst, leader=other_stu, name="Team Baseline", academic_year="2026-27"
    )
    other_problem = ProblemStatement.objects.create(
        institution=inst,
        submitted_by=supervisor,
        title="Traffic Queue Baseline",
        description="Baseline study",
        department="CSE",
        academic_year="2026-27",
        status=ProblemStatement.Status.ALLOCATED,
    )
    other_alloc = ProjectAllocation.objects.create(
        institution=inst, team=other_team, problem_statement=other_problem, supervisor=supervisor
    )
    other_ms = Milestone.objects.create(
        institution=inst,
        allocation=other_alloc,
        title="Baseline Design",
        due_date=date.today() + timedelta(days=14),
    )
    other_deliv = Deliverable.objects.create(
        institution=inst,
        milestone=other_ms,
        title="Baseline.txt",
        deliverable_type=Deliverable.DeliverableType.DOCUMENT,
    )
    shared_text = (
        "Autonomous intersection signal optimization using edge vision vehicle counting "
        "and adaptive green wave scheduling over MQTT broker telemetry pipelines."
    )
    shared_pdf = (
        f"%PDF-1.4\n1 0 obj << /Type /Catalog >> endobj\n"
        f"2 0 obj << /Length {len(shared_text) + 12} >> stream\n"
        f"BT ({shared_text}) Tj ET\nendstream\n%%EOF\n"
    ).encode()
    DeliverableVersion.objects.create(
        institution=inst,
        deliverable=other_deliv,
        version_number=1,
        submitted_by=other_stu,
        file=SimpleUploadedFile("baseline.pdf", shared_pdf, content_type="application/pdf"),
        original_filename="baseline.pdf",
        file_size=len(shared_pdf),
        mime_type="application/pdf",
        checksum="b" * 64,
    )

    client.force_login(leader)
    with django_capture_on_commit_callbacks(execute=True):
        upload_resp = client.post(
            reverse("milestones:submit", kwargs={"pk": deliverable.id}),
            {"file": SimpleUploadedFile("design.pdf", shared_pdf, content_type="application/pdf")},
        )
    assert upload_resp.status_code == 302
    version = DeliverableVersion.objects.get(deliverable=deliverable, version_number=1)

    client.force_login(coordinator)
    with django_capture_on_commit_callbacks(execute=True):
        trig_resp = client.post(reverse("similarity:trigger", kwargs={"version_id": version.id}))
    assert trig_resp.status_code == 302
    sim_report = (
        SimilarityReport.objects.filter(deliverable_version=version).order_by("-created_at").first()
    )
    assert sim_report is not None
    assert sim_report.similarity_score is not None
    assert sim_report.similarity_score >= Decimal("50.00")
    assert sim_report.is_flagged is True

    review_resp = client.post(
        reverse("similarity:review", kwargs={"pk": sim_report.id}),
        {
            "decision": SimilarityReport.ReviewStatus.CLEARED,
            "notes": "Shared institutional boilerplate approved.",
        },
    )
    assert review_resp.status_code == 302
    sim_report.refresh_from_db()
    assert sim_report.review_status == SimilarityReport.ReviewStatus.CLEARED

    # ------------------------------------------------------------------
    # Journey 5: Multi-Examiner Rubric Evaluation & >15% Moderation Resolution
    # ------------------------------------------------------------------
    from apps.evaluations.services import create_rubric

    rubric = create_rubric(
        actor=coordinator,
        name="Capstone Defence Rubric",
        programme="B.Tech CSE",
        criteria=[
            {"key": "design", "name": "System Design", "max_score": "50.00", "weight": "0.50"},
            {"key": "impl", "name": "Implementation", "max_score": "50.00", "weight": "0.50"},
        ],
    )
    viva = VivaSchedule.objects.create(
        institution=inst,
        allocation=alloc,
        scheduled_at=timezone.now() + timedelta(days=2),
        venue="Room CS-204",
    )
    viva.examiners.add(examiner1, examiner2)

    client.force_login(examiner1)
    assert (
        client.post(
            reverse("evaluations:submit_score", kwargs={"allocation_id": alloc.id}),
            {
                "rubric_id": str(rubric.id),
                "score_design": "45.00",
                "score_impl": "45.00",
                "comments": "Excellent working prototype.",
                "is_final": "true",
            },
        ).status_code
        == 302
    )

    client.force_login(examiner2)
    assert (
        client.post(
            reverse("evaluations:submit_score", kwargs={"allocation_id": alloc.id}),
            {
                "rubric_id": str(rubric.id),
                "score_design": "25.00",
                "score_impl": "30.00",
                "comments": "Needs deeper fault analysis.",
                "is_final": "true",
            },
        ).status_code
        == 302
    )
    assert Evaluation.objects.filter(allocation=alloc, is_final=True).count() == 2
    moderation = Moderation.objects.get(
        allocation=alloc, rubric=rubric, status=Moderation.Status.PENDING
    )
    assert moderation.divergence_percentage == Decimal("35.00")

    client.force_login(coordinator)
    mod_resp = client.post(
        reverse("evaluations:resolve_moderation", kwargs={"pk": moderation.id}),
        {"moderated_score": "76.50", "resolution": "Panel reconciled score."},
    )
    assert mod_resp.status_code == 302
    moderation.refresh_from_db()
    assert moderation.status == Moderation.Status.RESOLVED
    assert moderation.moderated_score == Decimal("76.50")

    # ------------------------------------------------------------------
    # Journey 6: External Sponsor Grading Firewall (Web UI + REST API)
    # ------------------------------------------------------------------
    client.force_login(sponsor_user)
    for url in [
        reverse("evaluations:examiner_queue"),
        reverse("evaluations:rubrics"),
        reverse("evaluations:vivas"),
        reverse("evaluations:moderation_queue"),
        reverse("dashboards:examiner_variance"),
        reverse("dashboards:export_eval_pdf"),
    ]:
        assert client.get(url).status_code == 403

    sponsor_api = APIClient()
    sponsor_api.force_authenticate(user=sponsor_user)
    for api_url in [
        "/api/v1/evaluations/rubrics/",
        "/api/v1/evaluations/vivas/",
        "/api/v1/evaluations/scores/",
        "/api/v1/evaluations/moderations/",
        f"/api/v1/evaluations/summary/{alloc.id}/",
        "/api/v1/dashboards/overview/",
        "/api/v1/dashboards/examiner-variance/",
    ]:
        assert sponsor_api.get(api_url).status_code == 403

    # ------------------------------------------------------------------
    # Journey 7: Institutional Archive & Public Showcase w/ Redaction
    # ------------------------------------------------------------------
    client.force_login(leader)
    archive_pdf = SimpleUploadedFile(
        "thesis_final.pdf",
        b"%PDF-1.4\n1 0 obj << /Type /Catalog >> endobj\n%%EOF\n",
        content_type="application/pdf",
    )
    arch_resp = client.post(
        reverse("archive:create", kwargs={"allocation_id": alloc.id}),
        {
            "abstract": "Edge vision smart traffic controller reducing wait times by 28 percent.",
            "keywords": "edge-ai, computer-vision, smart-city",
            "final_report": archive_pdf,
            "repository_url": "https://github.com/internal-confidential/traffic-edge",
            "outcomes_json": "[]",
        },
    )
    assert arch_resp.status_code == 302
    entry = ArchiveEntry.objects.get(allocation=alloc)

    client.logout()
    assert client.get(reverse("showcase:detail", kwargs={"pk": entry.id})).status_code == 404

    client.force_login(coordinator)
    perm_resp = client.post(
        reverse("archive:permission", kwargs={"pk": entry.id}),
        {
            "is_public": "on",
            "restricted_fields": ["sponsor_name", "repository_url", "final_report"],
        },
    )
    assert perm_resp.status_code == 302

    client.logout()
    public_resp = client.get(reverse("showcase:detail", kwargs={"pk": entry.id}))
    assert public_resp.status_code == 200
    assert b"Edge Vision Traffic Optimizer" in public_resp.content
    assert b"E2E Robotics Labs" not in public_resp.content
    assert b"internal-confidential" not in public_resp.content
    assert b"76.50" not in public_resp.content
