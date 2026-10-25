"""Tests for Milestones, Immutable Deliverable Versions, Upload Security, and Beat Tasks."""

from datetime import timedelta
from unittest.mock import patch

import pytest
from django.contrib.admin.sites import AdminSite
from django.core.exceptions import PermissionDenied, ValidationError
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management import call_command
from django.test import TransactionTestCase
from django.urls import reverse
from django.utils import timezone
from rest_framework.test import APIClient

from apps.accounts.roles import ROLE_COORDINATOR, ROLE_SPONSOR, ROLE_STUDENT, ROLE_SUPERVISOR
from apps.accounts.tests.factories import InstitutionFactory, UserFactory
from apps.allocations.tests.factories import ProjectAllocationFactory
from apps.common.models import Notification
from apps.milestones.admin import DeliverableVersionAdmin
from apps.milestones.models import DeliverableVersion, Milestone, MilestoneTemplate
from apps.milestones.services import (
    apply_template_to_allocation,
    approve_milestone,
    submit_deliverable_version,
)
from apps.milestones.signals import deliverable_version_submitted
from apps.milestones.tasks import mark_overdue_milestones
from apps.milestones.tests.factories import (
    DeliverableFactory,
    MilestoneFactory,
    MilestoneTemplateFactory,
)
from apps.problems.models import ProblemStatement
from apps.problems.tests.factories import ProblemStatementFactory
from apps.sponsors.tests.factories import SponsorFactory
from apps.teams.models import Team, TeamMember
from apps.teams.tests.factories import TeamFactory


def _make_pdf(
    name: str = "report.pdf", payload: bytes = b"%PDF-1.4\n1 0 obj\n%%EOF"
) -> SimpleUploadedFile:
    return SimpleUploadedFile(name, payload, content_type="application/pdf")


@pytest.mark.django_db
class TestDeliverableSecurityAndImmutability:
    def test_spoofed_exe_and_oversized_upload_rejected(self):
        inst = InstitutionFactory()
        student = UserFactory(institution=inst, role=ROLE_STUDENT)
        team = TeamFactory(institution=inst, leader=student, status=Team.Status.LOCKED)
        alloc = ProjectAllocationFactory(institution=inst, team=team)
        milestone = MilestoneFactory(institution=inst, allocation=alloc)
        deliverable = DeliverableFactory(institution=inst, milestone=milestone)

        spoofed_exe = SimpleUploadedFile(
            "malware.pdf",
            b"MZ\x90\x00\x03\x00\x00\x00",
            content_type="application/pdf",
        )
        with pytest.raises(ValidationError, match="does not match"):
            submit_deliverable_version(
                deliverable_id=deliverable.id,
                user=student,
                uploaded_file=spoofed_exe,
            )

        oversized = _make_pdf("huge.pdf")
        oversized.size = 55 * 1024 * 1024  # 55 MB > 50 MB limit
        with pytest.raises(ValidationError, match="50 MB"):
            submit_deliverable_version(
                deliverable_id=deliverable.id,
                user=student,
                uploaded_file=oversized,
            )

    def test_deliverable_version_immutable_and_forged_fields_ignored(self):
        inst = InstitutionFactory()
        student = UserFactory(institution=inst, role=ROLE_STUDENT)
        team = TeamFactory(institution=inst, leader=student, status=Team.Status.LOCKED)
        alloc = ProjectAllocationFactory(institution=inst, team=team)
        milestone = MilestoneFactory(institution=inst, allocation=alloc)
        deliverable = DeliverableFactory(institution=inst, milestone=milestone)

        api = APIClient()
        api.force_authenticate(user=student)
        resp = api.post(
            f"/api/v1/deliverables/{deliverable.id}/submit/",
            {
                "file": _make_pdf("v1.pdf"),
                "version_number": 99,
                "submitted_at": "1999-01-01T00:00:00Z",
            },
            format="multipart",
        )
        assert resp.status_code == 201
        assert resp.data["version_number"] == 1
        version = DeliverableVersion.objects.get(id=resp.data["id"])
        assert version.submitted_at.year >= 2026

        # Direct ORM modification or deletion must fail.
        version.original_filename = "tampered.pdf"
        with pytest.raises(ValidationError, match="immutable"):
            version.save()
        with pytest.raises(PermissionDenied, match="immutable"):
            version.delete()

        admin_view = DeliverableVersionAdmin(DeliverableVersion, AdminSite())
        assert admin_view.has_change_permission(None, version) is False
        assert admin_view.has_delete_permission(None, version) is False

    def test_cross_team_and_cross_sponsor_download_blocked_and_presigned_used(self, client):
        inst = InstitutionFactory()
        student_a = UserFactory(institution=inst, role=ROLE_STUDENT)
        student_b = UserFactory(institution=inst, role=ROLE_STUDENT)
        sponsor_user_a = UserFactory(institution=inst, role=ROLE_SPONSOR, is_external=True)
        sponsor_user_b = UserFactory(institution=inst, role=ROLE_SPONSOR, is_external=True)

        sponsor_a = SponsorFactory(
            institution=inst, contact_person=sponsor_user_a, is_verified=True
        )
        SponsorFactory(institution=inst, contact_person=sponsor_user_b, is_verified=True)

        problem_a = ProblemStatementFactory(
            institution=inst,
            sponsor=sponsor_a,
            is_sponsored=True,
            status=ProblemStatement.Status.ALLOCATED,
        )
        team_a = TeamFactory(institution=inst, leader=student_a, status=Team.Status.LOCKED)
        TeamFactory(institution=inst, leader=student_b, status=Team.Status.LOCKED)
        alloc_a = ProjectAllocationFactory(
            institution=inst,
            team=team_a,
            problem_statement=problem_a,
        )
        milestone_a = MilestoneFactory(institution=inst, allocation=alloc_a)
        deliv_a = DeliverableFactory(institution=inst, milestone=milestone_a)

        version = submit_deliverable_version(
            deliverable_id=deliv_a.id,
            user=student_a,
            uploaded_file=_make_pdf("srs.pdf"),
        )

        # Student from Team B -> 403
        client.force_login(student_b)
        assert client.get(reverse("milestones:download", args=[version.id])).status_code == 403

        # Sponsor B (unrelated project) -> 403
        client.force_login(sponsor_user_b)
        assert client.get(reverse("milestones:download", args=[version.id])).status_code == 403

        # Sponsor A (verified owner of Problem A) -> allowed + sees milestone on sponsor portal
        client.force_login(sponsor_user_a)
        portal_resp = client.get(reverse("sponsors:portal"))
        assert portal_resp.status_code == 200
        assert milestone_a.title in portal_resp.content.decode()

        with patch(
            "apps.milestones.services.generate_presigned_download_url",
            return_value="https://minio.local/presigned/srs.pdf?X-Amz-Signature=abc",
        ):
            dl_resp = client.get(reverse("milestones:download", args=[version.id]))
            assert dl_resp.status_code == 302
            assert "minio.local/presigned/srs.pdf" in dl_resp["Location"]

            api = APIClient()
            api.force_authenticate(user=sponsor_user_a)
            api_dl = api.get(f"/api/v1/deliverables/versions/{version.id}/download/")
            assert api_dl.status_code == 200
            assert "minio.local/presigned" in api_dl.data["download_url"]


@pytest.mark.django_db
class TestMilestoneWorkflowAndTasks:
    def test_overdue_celery_task_and_seed_templates(self):
        call_command("seed_data")
        assert MilestoneTemplate.objects.filter(programme="B.Tech CSE").exists()
        assert MilestoneTemplate.objects.filter(programme="M.Tech AI").exists()

        inst = InstitutionFactory()
        sup = UserFactory(institution=inst, role=ROLE_SUPERVISOR)
        s1 = UserFactory(institution=inst, role=ROLE_STUDENT)
        team = TeamFactory(institution=inst, leader=s1, status=Team.Status.LOCKED)
        alloc = ProjectAllocationFactory(institution=inst, team=team, supervisor=sup)

        past_ms = MilestoneFactory(
            institution=inst,
            allocation=alloc,
            due_date=timezone.localdate() - timedelta(days=2),
            status=Milestone.Status.PENDING,
        )
        future_ms = MilestoneFactory(
            institution=inst,
            allocation=alloc,
            due_date=timezone.localdate() + timedelta(days=5),
            status=Milestone.Status.PENDING,
        )

        updated_count = mark_overdue_milestones.apply().get()
        assert updated_count == 1
        past_ms.refresh_from_db()
        future_ms.refresh_from_db()
        assert past_ms.status == Milestone.Status.OVERDUE
        assert future_ms.status == Milestone.Status.PENDING
        assert Notification.objects.filter(recipient=s1, event="milestone_overdue").exists()
        assert Notification.objects.filter(recipient=sup, event="milestone_overdue").exists()

    def test_milestone_ui_template_approval_and_htmx_filter(self, client):
        inst = InstitutionFactory()
        coord = UserFactory(institution=inst, role=ROLE_COORDINATOR)
        sup = UserFactory(institution=inst, role=ROLE_SUPERVISOR)
        student = UserFactory(institution=inst, role=ROLE_STUDENT)
        team = TeamFactory(institution=inst, leader=student, status=Team.Status.LOCKED)
        alloc = ProjectAllocationFactory(institution=inst, team=team, supervisor=sup)
        tmpl = MilestoneTemplateFactory(institution=inst)

        created = apply_template_to_allocation(
            allocation_id=alloc.id,
            template_id=tmpl.id,
            start_date=timezone.localdate(),
            actor=coord,
        )
        assert len(created) == 1
        milestone = created[0]
        deliv = milestone.deliverables.first()

        # Student uploads via HTML UI
        client.force_login(student)
        assert client.get(reverse("milestones:board")).status_code == 200
        up_resp = client.post(
            reverse("milestones:submit", args=[deliv.id]),
            data={"file": _make_pdf("ui_doc.pdf")},
        )
        assert up_resp.status_code == 302
        milestone.refresh_from_db()
        assert milestone.status == Milestone.Status.SUBMITTED

        # Supervisor approves + filters HTMX
        client.force_login(sup)
        app_resp = client.post(reverse("milestones:approve", args=[milestone.id]))
        assert app_resp.status_code == 302
        milestone.refresh_from_db()
        assert milestone.status == Milestone.Status.APPROVED

        htmx_resp = client.get(
            reverse("milestones:board"),
            data={"status": "approved"},
            HTTP_HX_REQUEST="true",
        )
        assert htmx_resp.status_code == 200
        assert milestone.title in htmx_resp.content.decode()

        # Apply template & create custom milestone views
        assert client.get(reverse("milestones:apply_template")).status_code == 200
        assert client.get(reverse("milestones:create")).status_code == 200
        custom_resp = client.post(
            reverse("milestones:create"),
            data={
                "allocation_id": str(alloc.id),
                "title": "Extra Viva Check",
                "description": "Prepare final deck",
                "due_date": (timezone.localdate() + timedelta(days=10)).isoformat(),
                "deliverable_title": "Viva Deck",
                "deliverable_type": "presentation",
            },
        )
        assert custom_resp.status_code == 302
        assert Milestone.objects.filter(allocation=alloc, title="Extra Viva Check").exists()


class TestDeliverableVersionAtomicity(TransactionTestCase):
    def test_sequential_submissions_increment_versions_and_emit_signal(self):
        inst = InstitutionFactory()
        student = UserFactory(institution=inst, role=ROLE_STUDENT)
        sup = UserFactory(institution=inst, role=ROLE_SUPERVISOR)
        team = TeamFactory(institution=inst, leader=student, status=Team.Status.LOCKED)
        TeamMember.objects.get_or_create(
            institution=inst,
            team=team,
            student=student,
            defaults={"role_in_team": "leader", "academic_year": team.academic_year},
        )
        alloc = ProjectAllocationFactory(institution=inst, team=team, supervisor=sup)
        milestone = MilestoneFactory(institution=inst, allocation=alloc)
        deliverable = DeliverableFactory(institution=inst, milestone=milestone)

        received_signals = []

        def _capture(sender, version_id, **kwargs):
            received_signals.append(version_id)

        deliverable_version_submitted.connect(_capture)
        try:
            v1 = submit_deliverable_version(
                deliverable_id=deliverable.id,
                user=student,
                uploaded_file=_make_pdf("sub_v1.pdf"),
            )
            v2 = submit_deliverable_version(
                deliverable_id=deliverable.id,
                user=student,
                uploaded_file=_make_pdf("sub_v2.pdf"),
            )
            assert v1.version_number == 1
            assert v2.version_number == 2
            assert len(received_signals) == 2
            assert received_signals == [v1.id, v2.id]
        finally:
            deliverable_version_submitted.disconnect(_capture)

        # Clean approval sanity check
        approved = approve_milestone(milestone_id=milestone.id, actor=sup)
        assert approved.status == Milestone.Status.APPROVED
