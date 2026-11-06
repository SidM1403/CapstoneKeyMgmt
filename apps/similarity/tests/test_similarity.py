"""Tests for Automated Originality & Code Similarity Pipeline (Phase 5)."""

import io
import zipfile
from decimal import Decimal
from unittest.mock import patch

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import override_settings
from django.urls import reverse
from rest_framework.test import APIClient

from apps.accounts.roles import ROLE_COORDINATOR, ROLE_SPONSOR, ROLE_STUDENT, ROLE_SUPERVISOR
from apps.accounts.services import assign_role
from apps.accounts.tests.factories import InstitutionFactory, UserFactory
from apps.allocations.tests.factories import ProjectAllocationFactory
from apps.common.models import AuditLog, Notification
from apps.milestones.models import Deliverable, DeliverableVersion
from apps.milestones.services import submit_deliverable_version
from apps.milestones.tests.factories import DeliverableFactory, MilestoneFactory
from apps.similarity.models import SimilarityReport
from apps.similarity.runners import (
    MAX_ZIP_MEMBERS,
    RunnerExecutionError,
    UnsafeArchiveError,
    extract_safe_zip_text,
)
from apps.similarity.services import (
    execute_similarity_check,
    queue_similarity_check,
    review_similarity_report,
)
from apps.sponsors.models import Sponsor
from apps.teams.tests.factories import TeamFactory


def _build_pdf_file(filename: str, body_text: str) -> SimpleUploadedFile:
    payload = (
        f"%PDF-1.4\n1 0 obj << /Type /Catalog >> endobj\n"
        f"2 0 obj << /Length {len(body_text) + 12} >> stream\n"
        f"BT ({body_text}) Tj ET\nendstream\n%%EOF\n"
    ).encode()
    return SimpleUploadedFile(filename, payload, content_type="application/pdf")


def _build_zip_file(filename: str, files: dict[str, str | bytes]) -> SimpleUploadedFile:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        for member_name, content in files.items():
            zf.writestr(member_name, content)
    return SimpleUploadedFile(filename, buf.getvalue(), content_type="application/zip")


@pytest.mark.django_db
def test_identical_pdf_submissions_across_teams_flag_high_similarity_and_notify(
    django_capture_on_commit_callbacks,
):
    inst = InstitutionFactory()
    coordinator = UserFactory(institution=inst, role=ROLE_COORDINATOR)
    supervisor = UserFactory(institution=inst, role=ROLE_SUPERVISOR)
    student_a = UserFactory(institution=inst, role=ROLE_STUDENT)
    student_b = UserFactory(institution=inst, role=ROLE_STUDENT)

    team_a = TeamFactory(institution=inst, leader=student_a)
    team_b = TeamFactory(institution=inst, leader=student_b)

    alloc_a = ProjectAllocationFactory(institution=inst, team=team_a, supervisor=supervisor)
    alloc_b = ProjectAllocationFactory(institution=inst, team=team_b, supervisor=supervisor)

    deliv_a = DeliverableFactory(
        milestone=MilestoneFactory(allocation=alloc_a),
        deliverable_type=Deliverable.DeliverableType.DOCUMENT,
    )
    deliv_b = DeliverableFactory(
        milestone=MilestoneFactory(allocation=alloc_b),
        deliverable_type=Deliverable.DeliverableType.DOCUMENT,
    )

    shared_text = (
        "Distributed consensus using Raft protocol ensures replicated state machines remain "
        "consistent across leader elections log replication and snapshot installation."
    )
    with django_capture_on_commit_callbacks(execute=True):
        ver_a = submit_deliverable_version(
            deliverable_id=deliv_a.id,
            user=student_a,
            uploaded_file=_build_pdf_file("report_team_a.pdf", shared_text),
        )
        ver_b = submit_deliverable_version(
            deliverable_id=deliv_b.id,
            user=student_b,
            uploaded_file=_build_pdf_file("report_team_b.pdf", shared_text),
        )

    assert ver_a.version_number == 1
    report_b = SimilarityReport.objects.get(deliverable_version=ver_b)
    assert report_b.status == SimilarityReport.Status.COMPLETED
    assert report_b.tool_used == SimilarityReport.ToolUsed.BUILTIN_TEXT
    assert report_b.similarity_score is not None
    assert report_b.similarity_score >= Decimal("90.00")
    assert report_b.is_flagged is True
    assert report_b.matched_sources
    assert report_b.matched_sources[0]["version_id"] == str(ver_a.id)
    assert report_b.report_file.name.endswith(".html")

    assert Notification.objects.filter(recipient=coordinator, event="similarity_flagged").exists()
    assert Notification.objects.filter(recipient=supervisor, event="similarity_flagged").exists()


@pytest.mark.django_db
def test_code_zip_similarity_detects_matching_python_code_while_unique_stays_unflagged(
    django_capture_on_commit_callbacks,
):
    inst = InstitutionFactory()
    supervisor = UserFactory(institution=inst, role=ROLE_SUPERVISOR)
    student_a = UserFactory(institution=inst, role=ROLE_STUDENT)
    student_b = UserFactory(institution=inst, role=ROLE_STUDENT)
    student_c = UserFactory(institution=inst, role=ROLE_STUDENT)

    team_a = TeamFactory(institution=inst, leader=student_a)
    team_b = TeamFactory(institution=inst, leader=student_b)
    team_c = TeamFactory(institution=inst, leader=student_c)

    alloc_a = ProjectAllocationFactory(institution=inst, team=team_a, supervisor=supervisor)
    alloc_b = ProjectAllocationFactory(institution=inst, team=team_b, supervisor=supervisor)
    alloc_c = ProjectAllocationFactory(institution=inst, team=team_c, supervisor=supervisor)

    code_shared = (
        "def compute_shortest_paths(graph_adj, source_node):\n"
        "    distances = {node: float('inf') for node in graph_adj}\n"
        "    distances[source_node] = 0\n"
        "    queue = [(0, source_node)]\n"
        "    while queue:\n"
        "        cur_dist, cur_node = queue.pop(0)\n"
        "        for nxt, weight in graph_adj[cur_node]:\n"
        "            if cur_dist + weight < distances[nxt]:\n"
        "                distances[nxt] = cur_dist + weight\n"
        "                queue.append((distances[nxt], nxt))\n"
        "    return distances\n"
    )
    code_unique = (
        "class MatrixFactorizationRecommender:\n"
        "    def __init__(self, latent_dims, learning_rate):\n"
        "        self.latent_dims = latent_dims\n"
        "        self.learning_rate = learning_rate\n"
        "    def fit_epoch(self, interactions):\n"
        "        loss_total = 0.0\n"
        "        for user_idx, item_idx, rating in interactions:\n"
        "            loss_total += (rating - 0.5) ** 2\n"
        "        return loss_total\n"
    )

    deliv_a = DeliverableFactory(
        milestone=MilestoneFactory(allocation=alloc_a),
        deliverable_type=Deliverable.DeliverableType.CODE,
    )
    deliv_b = DeliverableFactory(
        milestone=MilestoneFactory(allocation=alloc_b),
        deliverable_type=Deliverable.DeliverableType.CODE,
    )
    deliv_c = DeliverableFactory(
        milestone=MilestoneFactory(allocation=alloc_c),
        deliverable_type=Deliverable.DeliverableType.CODE,
    )

    with django_capture_on_commit_callbacks(execute=True):
        submit_deliverable_version(
            deliverable_id=deliv_a.id,
            user=student_a,
            uploaded_file=_build_zip_file("src_a.zip", {"algo/dijkstra.py": code_shared}),
        )
        ver_b = submit_deliverable_version(
            deliverable_id=deliv_b.id,
            user=student_b,
            uploaded_file=_build_zip_file("src_b.zip", {"solver/paths.py": code_shared}),
        )
        ver_c = submit_deliverable_version(
            deliverable_id=deliv_c.id,
            user=student_c,
            uploaded_file=_build_zip_file("src_c.zip", {"ml/recommender.py": code_unique}),
        )

    rep_b = SimilarityReport.objects.get(deliverable_version=ver_b)
    rep_c = SimilarityReport.objects.get(deliverable_version=ver_c)
    assert rep_b.tool_used == SimilarityReport.ToolUsed.BUILTIN_CODE
    assert rep_b.is_flagged is True
    assert rep_b.similarity_score >= Decimal("90.00")

    assert rep_c.status == SimilarityReport.Status.COMPLETED
    assert rep_c.is_flagged is False
    assert rep_c.similarity_score < Decimal("25.00")


def test_extract_safe_zip_text_rejects_zip_slip_and_zip_bomb_guards():
    evil_slip = _build_zip_file("slip.zip", {"../../etc/passwd": "root:x:0:0"})
    with pytest.raises(UnsafeArchiveError, match="unsafe path traversal"):
        extract_safe_zip_text(evil_slip.read())

    bomb_zip = _build_zip_file("bomb.zip", {"huge.txt": "A" * 2048})
    with pytest.raises(UnsafeArchiveError, match="exceeds safety limit"):
        extract_safe_zip_text(bomb_zip.read(), max_total_bytes=512)

    many_files = {f"f_{idx}.txt": "x" for idx in range(MAX_ZIP_MEMBERS + 1)}
    crowded_zip = _build_zip_file("crowded.zip", many_files)
    with pytest.raises(UnsafeArchiveError, match="too many entries"):
        extract_safe_zip_text(crowded_zip.read())


@pytest.mark.django_db
def test_unsafe_archive_or_runner_failure_marks_failed_without_losing_deliverable(
    django_capture_on_commit_callbacks,
):
    inst = InstitutionFactory()
    supervisor = UserFactory(institution=inst, role=ROLE_SUPERVISOR)
    student = UserFactory(institution=inst, role=ROLE_STUDENT)
    team = TeamFactory(institution=inst, leader=student)
    alloc = ProjectAllocationFactory(institution=inst, team=team, supervisor=supervisor)
    deliv = DeliverableFactory(
        milestone=MilestoneFactory(allocation=alloc),
        deliverable_type=Deliverable.DeliverableType.CODE,
    )

    zip_slip_upload = _build_zip_file("bad.zip", {"../outside.py": "print('evil')"})
    with django_capture_on_commit_callbacks(execute=True):
        ver = submit_deliverable_version(
            deliverable_id=deliv.id,
            user=student,
            uploaded_file=zip_slip_upload,
        )

    assert DeliverableVersion.objects.filter(id=ver.id).exists()
    failed_report = SimilarityReport.objects.get(deliverable_version=ver)
    assert failed_report.status == SimilarityReport.Status.FAILED
    assert "unsafe path traversal" in failed_report.error_message.lower()

    # External runner unconfigured failure (MOSS) must also fail cleanly
    with override_settings(SIMILARITY_PROVIDER="moss", MOSS_USER_ID=""):
        with django_capture_on_commit_callbacks(execute=True):
            queued = queue_similarity_check(deliverable_version_id=ver.id, institution_id=inst.id)
        queued.refresh_from_db()
        assert queued.status == SimilarityReport.Status.FAILED
        assert "not configured" in queued.error_message.lower()

    # Simulated generic runner error should fail gracefully with sanitized error
    with patch(
        "apps.similarity.services.get_similarity_runner",
        side_effect=RunnerExecutionError("JPlag timed out"),
    ):
        queued_2 = SimilarityReport.objects.create(
            institution=inst, deliverable_version=ver, status=SimilarityReport.Status.QUEUED
        )
        res = execute_similarity_check(report_id=queued_2.id)
        assert res.status == SimilarityReport.Status.FAILED
        assert "timed out" in res.error_message.lower()


@pytest.mark.django_db
def test_coordinator_supervisor_review_queue_htmx_and_api_with_audit_log(
    client,
    django_capture_on_commit_callbacks,
):
    inst = InstitutionFactory()
    coordinator = UserFactory(institution=inst, role=ROLE_COORDINATOR)
    supervisor = UserFactory(institution=inst, role=ROLE_SUPERVISOR)
    student_a = UserFactory(institution=inst, role=ROLE_STUDENT)
    student_b = UserFactory(institution=inst, role=ROLE_STUDENT)
    team_a = TeamFactory(institution=inst, leader=student_a)
    team_b = TeamFactory(institution=inst, leader=student_b)
    alloc_a = ProjectAllocationFactory(institution=inst, team=team_a, supervisor=supervisor)
    alloc_b = ProjectAllocationFactory(institution=inst, team=team_b, supervisor=supervisor)
    deliv_a = DeliverableFactory(milestone=MilestoneFactory(allocation=alloc_a))
    deliv_b = DeliverableFactory(milestone=MilestoneFactory(allocation=alloc_b))

    shared_pdf = "Automated similarity verification text matching paragraph for review queue."
    with django_capture_on_commit_callbacks(execute=True):
        submit_deliverable_version(
            deliverable_id=deliv_a.id,
            user=student_a,
            uploaded_file=_build_pdf_file("a.pdf", shared_pdf),
        )
        ver_b = submit_deliverable_version(
            deliverable_id=deliv_b.id,
            user=student_b,
            uploaded_file=_build_pdf_file("b.pdf", shared_pdf),
        )

    report = SimilarityReport.objects.get(deliverable_version=ver_b)

    # Coordinator UI queue + HTMX filter + download + review
    client.force_login(coordinator)
    resp_full = client.get(reverse("similarity:queue"))
    assert resp_full.status_code == 200
    assert b"b.pdf" in resp_full.content

    resp_htmx = client.get(reverse("similarity:queue") + "?filter=flagged", HTTP_HX_REQUEST="true")
    assert resp_htmx.status_code == 200
    assert b"b.pdf" in resp_htmx.content

    resp_dl = client.get(reverse("similarity:download", kwargs={"pk": report.id}))
    assert resp_dl.status_code == 200

    # Coordinator submits review via UI
    resp_rev = client.post(
        reverse("similarity:review", kwargs={"pk": report.id}),
        {"decision": SimilarityReport.ReviewStatus.CLEARED, "notes": "Verified properly cited."},
    )
    assert resp_rev.status_code == 302
    report.refresh_from_db()
    assert report.review_status == SimilarityReport.ReviewStatus.CLEARED
    assert report.reviewed_by == coordinator
    assert AuditLog.objects.filter(
        action="similarity_report_reviewed", target_id=str(report.id)
    ).exists()

    # Supervisor uses DRF API to confirm plagiarism and trigger re-check
    api_client = APIClient()
    api_client.force_authenticate(user=supervisor)
    api_list = api_client.get("/api/v1/similarity/")
    assert api_list.status_code == 200
    assert len(api_list.data["results"]) >= 1

    api_rev = api_client.post(
        f"/api/v1/similarity/{report.id}/review/",
        {
            "decision": SimilarityReport.ReviewStatus.CONFIRMED_PLAGIARISM,
            "notes": "Verbatim match.",
        },
        format="json",
    )
    assert api_rev.status_code == 200
    assert api_rev.data["review_status"] == SimilarityReport.ReviewStatus.CONFIRMED_PLAGIARISM

    with django_capture_on_commit_callbacks(execute=True):
        api_chk = api_client.post(
            "/api/v1/similarity/check/",
            {"deliverable_version_id": str(ver_b.id)},
            format="json",
        )
    assert api_chk.status_code == 202

    api_dl = api_client.get(f"/api/v1/similarity/{report.id}/download/")
    assert api_dl.status_code == 200


@pytest.mark.django_db
def test_external_sponsor_and_student_receive_403_on_all_similarity_endpoints(
    client,
    django_capture_on_commit_callbacks,
):
    inst = InstitutionFactory()
    supervisor = UserFactory(institution=inst, role=ROLE_SUPERVISOR)
    student = UserFactory(institution=inst, role=ROLE_STUDENT)
    sponsor = UserFactory(institution=inst, role=ROLE_SPONSOR, is_external=True)
    # Also ensure an internal-flagged user holding ROLE_SPONSOR with active Sponsor record is denied
    sponsor_dual = UserFactory(institution=inst, is_external=False)
    assign_role(user=sponsor_dual, role_name=ROLE_SPONSOR)
    Sponsor.objects.create(
        institution=inst,
        contact_person=sponsor_dual,
        company_name="Acme Tech",
        industry="Software",
    )

    team = TeamFactory(institution=inst, leader=student)
    alloc = ProjectAllocationFactory(institution=inst, team=team, supervisor=supervisor)
    deliv = DeliverableFactory(milestone=MilestoneFactory(allocation=alloc))

    with django_capture_on_commit_callbacks(execute=True):
        ver = submit_deliverable_version(
            deliverable_id=deliv.id,
            user=student,
            uploaded_file=_build_pdf_file("solo.pdf", "Independent capstone report text."),
        )
    report = SimilarityReport.objects.get(deliverable_version=ver)

    for forbidden_user in (sponsor, sponsor_dual, student):
        client.force_login(forbidden_user)
        assert client.get(reverse("similarity:queue")).status_code == 403
        assert (
            client.get(reverse("similarity:download", kwargs={"pk": report.id})).status_code == 403
        )
        assert (
            client.post(
                reverse("similarity:review", kwargs={"pk": report.id}),
                {"decision": SimilarityReport.ReviewStatus.CLEARED, "notes": "x"},
            ).status_code
            == 403
        )

        api = APIClient()
        api.force_authenticate(user=forbidden_user)
        assert api.get("/api/v1/similarity/").status_code == 403
        assert api.get(f"/api/v1/similarity/{report.id}/download/").status_code == 403
        assert (
            api.post(
                "/api/v1/similarity/check/",
                {"deliverable_version_id": str(ver.id)},
                format="json",
            ).status_code
            == 403
        )
        assert (
            api.post(
                f"/api/v1/similarity/{report.id}/review/",
                {"decision": SimilarityReport.ReviewStatus.CLEARED, "notes": "x"},
                format="json",
            ).status_code
            == 403
        )

    # Direct service-level review call from sponsor must also raise PermissionDenied
    from django.core.exceptions import PermissionDenied

    with pytest.raises(PermissionDenied):
        review_similarity_report(
            report_id=report.id,
            reviewer=sponsor,
            decision=SimilarityReport.ReviewStatus.CLEARED,
        )
