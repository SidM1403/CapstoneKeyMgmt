"""Tests for Supervision Meeting Logs, Access Controls, and Mocked PyGithub Async Sync."""

from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import pytest
from django.core.exceptions import PermissionDenied
from django.urls import reverse
from django.utils import timezone
from github import GithubException, RateLimitExceededException
from rest_framework.test import APIClient

from apps.accounts.roles import ROLE_STUDENT, ROLE_SUPERVISOR
from apps.accounts.tests.factories import InstitutionFactory, UserFactory
from apps.allocations.tests.factories import ProjectAllocationFactory
from apps.common.models import Notification
from apps.supervision.models import MeetingLog, ProjectRepositoryLink
from apps.supervision.services import (
    link_repository,
    record_meeting_notes,
    schedule_meeting,
    submit_supervisor_feedback,
)
from apps.supervision.tasks import sync_repository_activity
from apps.teams.models import Team
from apps.teams.tests.factories import TeamFactory


@pytest.mark.django_db
class TestSupervisionMeetingsAndPermissions:
    def test_meeting_lifecycle_and_supervisor_only_feedback(self, client):
        inst = InstitutionFactory()
        sup = UserFactory(institution=inst, role=ROLE_SUPERVISOR)
        student = UserFactory(institution=inst, role=ROLE_STUDENT)
        outsider = UserFactory(institution=inst, role=ROLE_STUDENT)

        team = TeamFactory(institution=inst, leader=student, status=Team.Status.LOCKED)
        TeamFactory(institution=inst, leader=outsider, status=Team.Status.LOCKED)
        alloc = ProjectAllocationFactory(institution=inst, team=team, supervisor=sup)

        meeting = schedule_meeting(
            allocation_id=alloc.id,
            actor=student,
            scheduled_at=timezone.now() + timedelta(days=1),
            agenda="Discuss DB Schema",
            attendee_ids=[student.id, sup.id],
        )
        assert Notification.objects.filter(recipient=sup, event="meeting_scheduled").exists()

        # Student cannot submit formal supervisor_feedback.
        with pytest.raises(PermissionDenied):
            submit_supervisor_feedback(
                meeting_id=meeting.id,
                supervisor=student,
                feedback="Self-approved!",
            )

        record_meeting_notes(
            meeting_id=meeting.id,
            actor=student,
            notes="Finalized ER diagram.",
            action_items=["Write migrations", "Add indexes"],
        )
        updated = submit_supervisor_feedback(
            meeting_id=meeting.id,
            supervisor=sup,
            feedback="Good schema; add unique constraint on active allocations.",
        )
        assert updated.status == MeetingLog.Status.COMPLETED
        assert len(updated.action_items) == 2
        assert "unique constraint" in updated.supervisor_feedback

        # Outsider student cannot see meeting via DRF.
        api = APIClient()
        api.force_authenticate(user=outsider)
        assert api.get(f"/api/v1/supervision/meetings/{meeting.id}/").status_code == 404

        # Dashboard UI & DRF flows
        client.force_login(sup)
        resp = client.get(reverse("supervision:dashboard"))
        assert resp.status_code == 200
        assert "Discuss DB Schema" in resp.content.decode()

        sched_ui = client.post(
            reverse("supervision:schedule_meeting"),
            data={
                "allocation_id": str(alloc.id),
                "scheduled_at": (timezone.now() + timedelta(days=3)).strftime("%Y-%m-%dT%H:%M"),
                "agenda": "Sprint 2 UI",
            },
        )
        assert sched_ui.status_code == 302
        notes_ui = client.post(
            reverse("supervision:record_notes", args=[meeting.id]),
            data={"notes": "Updated notes", "action_items_text": "Deploy", "status": "completed"},
        )
        assert notes_ui.status_code == 302
        fb_ui = client.post(
            reverse("supervision:add_feedback", args=[meeting.id]),
            data={"supervisor_feedback": "Solid progress."},
        )
        assert fb_ui.status_code == 302
        with patch("apps.supervision.tasks.sync_repository_activity.delay"):
            repo_ui = client.post(
                reverse("supervision:link_repository"),
                data={
                    "allocation_id": str(alloc.id),
                    "provider": "github",
                    "repo_url": "https://github.com/example/ui-repo",
                },
            )
            assert repo_ui.status_code == 302

        api.force_authenticate(user=sup)
        assert api.get("/api/v1/supervision/meetings/").status_code == 200
        assert api.get("/api/v1/supervision/repositories/").status_code == 200


@pytest.mark.django_db
class TestGitRepositoryAsyncSync:
    def test_link_repository_queues_async_task_and_handles_valid_and_error_sync(
        self, django_capture_on_commit_callbacks
    ):
        inst = InstitutionFactory()
        student = UserFactory(institution=inst, role=ROLE_STUDENT)
        team = TeamFactory(institution=inst, leader=student, status=Team.Status.LOCKED)
        alloc = ProjectAllocationFactory(institution=inst, team=team)

        with (
            patch("apps.supervision.tasks.sync_repository_activity.delay") as mock_delay,
            django_capture_on_commit_callbacks(execute=True),
        ):
            link = link_repository(
                allocation_id=alloc.id,
                actor=student,
                provider=ProjectRepositoryLink.Provider.GITHUB,
                repo_url="https://github.com/example-uni/capstone-ai",
                access_token="ghp_testtoken123",
            )
        mock_delay.assert_called_once_with(str(link.id))

        # Mock successful PyGithub sync inside Celery task.
        fake_commit = SimpleNamespace(
            sha="abcdef1234567890",
            commit=SimpleNamespace(
                author=SimpleNamespace(
                    name="Alice Student",
                    date=datetime(2026, 11, 10, 12, 0, tzinfo=UTC),
                )
            ),
        )
        fake_repo = MagicMock()
        fake_repo.full_name = "example-uni/capstone-ai"
        fake_repo.get_commits.return_value = [fake_commit]

        with patch("github.Github") as mock_github_cls:
            mock_github_cls.return_value.get_repo.return_value = fake_repo
            res = sync_repository_activity.apply(args=[str(link.id)]).get()

        assert res["status"] == "synced"
        link.refresh_from_db()
        assert link.sync_status == ProjectRepositoryLink.SyncStatus.SYNCED
        assert link.commit_summary["recent_commit_count"] == 1
        assert link.commit_summary["contributors"] == ["Alice Student"]
        assert link.last_synced_at is not None

        # Rate limit exception degrades gracefully.
        with patch("github.Github") as mock_github_cls:
            mock_github_cls.return_value.get_repo.side_effect = RateLimitExceededException(
                403, {"message": "API rate limit exceeded"}, {}
            )
            rl_res = sync_repository_activity.apply(args=[str(link.id)]).get()

        assert rl_res["status"] == "rate_limited"
        link.refresh_from_db()
        assert link.sync_status == ProjectRepositoryLink.SyncStatus.ERROR
        assert "rate limit" in link.sync_error.lower()

        # Generic 404 GithubException degrades gracefully.
        with patch("github.Github") as mock_github_cls:
            mock_github_cls.return_value.get_repo.side_effect = GithubException(
                404, {"message": "Not Found"}, {}
            )
            err_res = sync_repository_activity.apply(args=[str(link.id)]).get()

        assert err_res["status"] == "error"
        link.refresh_from_db()
        assert link.sync_status == ProjectRepositoryLink.SyncStatus.ERROR
        assert "404" in link.sync_error
