"""Integration tests for preferences, dry-run/commit allocations, manual override, and RBAC."""

from unittest.mock import patch

import pytest
from django.core.exceptions import PermissionDenied, ValidationError
from django.test import TransactionTestCase
from django.urls import reverse
from rest_framework.test import APIClient

from apps.accounts.roles import ROLE_COORDINATOR, ROLE_STUDENT, ROLE_SUPERVISOR
from apps.accounts.tests.factories import InstitutionFactory, UserFactory
from apps.allocations.models import ProjectAllocation, TeamPreference
from apps.allocations.services import adjust_allocation, run_allocation, submit_preferences
from apps.common.models import AuditLog, Notification
from apps.problems.models import ProblemStatement
from apps.problems.tests.factories import ProblemStatementFactory
from apps.teams.models import Team
from apps.teams.services import create_team, invite_student, respond_invitation


def _create_forming_team(inst, leader, member, name, year="2026-2027"):
    team = create_team(institution=inst, leader=leader, name=name, academic_year=year)
    inv = invite_student(team=team, invited_by=leader, invitee=member)
    respond_invitation(invitation_id=inv.id, student=member, accept=True)
    return team


@pytest.mark.django_db
class TestAllocationWorkflow:
    def test_preference_submission_leader_only_and_published_required(self):
        inst = InstitutionFactory()
        leader = UserFactory(institution=inst, role=ROLE_STUDENT, department="CSE")
        member = UserFactory(institution=inst, role=ROLE_STUDENT, department="CSE")
        team = _create_forming_team(inst, leader, member, "Pref Team")

        pub = ProblemStatementFactory(
            institution=inst,
            academic_year="2026-2027",
            status=ProblemStatement.Status.PUBLISHED,
        )
        draft = ProblemStatementFactory(
            institution=inst,
            academic_year="2026-2027",
            status=ProblemStatement.Status.DRAFT,
        )

        with pytest.raises(PermissionDenied):
            submit_preferences(team_id=team.id, actor=member, problem_ids_in_order=[pub.id])

        with pytest.raises(ValidationError, match="published"):
            submit_preferences(team_id=team.id, actor=leader, problem_ids_in_order=[draft.id])

        prefs = submit_preferences(team_id=team.id, actor=leader, problem_ids_in_order=[pub.id])
        assert len(prefs) == 1
        assert TeamPreference.objects.filter(team=team, problem_statement=pub, rank=1).exists()

    def test_dry_run_makes_zero_db_writes_and_commit_locks_and_notifies(self):
        inst = InstitutionFactory()
        coord = UserFactory(institution=inst, role=ROLE_COORDINATOR)
        sup = UserFactory(
            institution=inst,
            role=ROLE_SUPERVISOR,
            department="CSE",
            expertise_areas=["Python"],
            max_supervision_slots=3,
        )
        s1 = UserFactory(
            institution=inst,
            role=ROLE_STUDENT,
            department="CSE",
            expertise_areas=["Python"],
        )
        s2 = UserFactory(institution=inst, role=ROLE_STUDENT, department="CSE")
        team = _create_forming_team(inst, s1, s2, "Gamma Team")

        problem = ProblemStatementFactory(
            institution=inst,
            academic_year="2026-2027",
            status=ProblemStatement.Status.PUBLISHED,
            required_skills=["Python"],
            min_team_size=2,
            max_team_size=4,
        )
        submit_preferences(team_id=team.id, actor=s1, problem_ids_in_order=[problem.id])

        notif_before = Notification.objects.count()
        audit_before = AuditLog.objects.count()

        preview = run_allocation(
            institution=inst,
            actor=coord,
            academic_year="2026-2027",
            dry_run=True,
        )
        assert preview.dry_run is True
        assert preview.assigned_count == 1
        assert ProjectAllocation.objects.count() == 0
        team.refresh_from_db()
        problem.refresh_from_db()
        assert team.status == Team.Status.FORMING
        assert problem.status == ProblemStatement.Status.PUBLISHED
        assert Notification.objects.count() == notif_before
        assert AuditLog.objects.count() == audit_before

        # Now commit live allocation.
        commit = run_allocation(
            institution=inst,
            actor=coord,
            academic_year="2026-2027",
            dry_run=False,
        )
        assert commit.dry_run is False
        assert commit.assigned_count == 1
        assert ProjectAllocation.objects.filter(team=team, problem_statement=problem).exists()
        team.refresh_from_db()
        problem.refresh_from_db()
        assert team.status == Team.Status.LOCKED
        assert problem.status == ProblemStatement.Status.ALLOCATED
        assert Notification.objects.filter(recipient=s1, event="allocation").exists()
        assert Notification.objects.filter(recipient=s2, event="allocation").exists()
        assert Notification.objects.filter(recipient=sup, event="allocation").exists()
        assert AuditLog.objects.filter(institution=inst, action="allocation_run_committed").exists()

    def test_manual_adjustment_swaps_problem_and_audits(self):
        inst = InstitutionFactory()
        coord = UserFactory(institution=inst, role=ROLE_COORDINATOR)
        sup1 = UserFactory(institution=inst, role=ROLE_SUPERVISOR, max_supervision_slots=2)
        sup2 = UserFactory(institution=inst, role=ROLE_SUPERVISOR, max_supervision_slots=2)
        s1 = UserFactory(institution=inst, role=ROLE_STUDENT, department="CSE")
        s2 = UserFactory(institution=inst, role=ROLE_STUDENT, department="CSE")
        team = _create_forming_team(inst, s1, s2, "Override Team")

        p1 = ProblemStatementFactory(
            institution=inst,
            academic_year="2026-2027",
            status=ProblemStatement.Status.PUBLISHED,
        )
        p2 = ProblemStatementFactory(
            institution=inst,
            academic_year="2026-2027",
            status=ProblemStatement.Status.PUBLISHED,
        )
        submit_preferences(team_id=team.id, actor=s1, problem_ids_in_order=[p1.id, p2.id])
        run_allocation(institution=inst, actor=coord, academic_year="2026-2027", dry_run=False)

        alloc = ProjectAllocation.objects.get(team=team)
        assert alloc.problem_statement_id == p1.id

        updated = adjust_allocation(
            allocation_id=alloc.id,
            actor=coord,
            new_problem_id=p2.id,
            new_supervisor_id=sup2.id if alloc.supervisor_id != sup2.id else sup1.id,
            notes="Coordinator rebalanced domain coverage",
        )
        p1.refresh_from_db()
        p2.refresh_from_db()
        assert p1.status == ProblemStatement.Status.PUBLISHED
        assert p2.status == ProblemStatement.Status.ALLOCATED
        assert updated.allocation_method == ProjectAllocation.Method.MANUAL
        audit = AuditLog.objects.filter(institution=inst, action="allocation_adjusted").latest(
            "timestamp"
        )
        assert audit.before["problem_statement_id"] == str(p1.id)
        assert audit.after["problem_statement_id"] == str(p2.id)

    def test_students_and_supervisors_blocked_from_running_allocation_api_and_ui(self, client):
        inst = InstitutionFactory()
        student = UserFactory(institution=inst, role=ROLE_STUDENT)
        supervisor = UserFactory(institution=inst, role=ROLE_SUPERVISOR)
        coordinator = UserFactory(institution=inst, role=ROLE_COORDINATOR)

        api = APIClient()
        for user in (student, supervisor):
            api.force_authenticate(user=user)
            resp = api.post(
                "/api/v1/allocations/run/",
                {"academic_year": "2026-2027", "dry_run": True},
                format="json",
            )
            assert resp.status_code == 403

            client.force_login(user)
            ui_resp = client.post(
                reverse("allocations:console"),
                data={"academic_year": "2026-2027", "dry_run": "on"},
            )
            assert ui_resp.status_code == 403

        api.force_authenticate(user=coordinator)
        ok_resp = api.post(
            "/api/v1/allocations/run/",
            {"academic_year": "2026-2027", "dry_run": True},
            format="json",
        )
        assert ok_resp.status_code == 200
        assert ok_resp.data["dry_run"] is True

    def test_allocation_ui_views_and_preference_api(self, client):
        inst = InstitutionFactory()
        coord = UserFactory(institution=inst, role=ROLE_COORDINATOR)
        sup = UserFactory(institution=inst, role=ROLE_SUPERVISOR, max_supervision_slots=2)
        s1 = UserFactory(institution=inst, role=ROLE_STUDENT, department="CSE")
        s2 = UserFactory(institution=inst, role=ROLE_STUDENT, department="CSE")
        team = _create_forming_team(inst, s1, s2, "UI Flow Team")
        p1 = ProblemStatementFactory(
            institution=inst,
            academic_year="2026-2027",
            status=ProblemStatement.Status.PUBLISHED,
        )
        p2 = ProblemStatementFactory(
            institution=inst,
            academic_year="2026-2027",
            status=ProblemStatement.Status.PUBLISHED,
        )

        # Leader submits preferences via HTML UI and API
        client.force_login(s1)
        assert client.get(reverse("allocations:list")).status_code == 200
        assert client.get(reverse("allocations:preferences")).status_code == 200
        pref_post = client.post(
            reverse("allocations:preferences"),
            data={f"rank_{p1.id}": "1", f"rank_{p2.id}": "2"},
        )
        assert pref_post.status_code == 302
        assert TeamPreference.objects.filter(team=team).count() == 2

        api = APIClient()
        api.force_authenticate(user=s1)
        pref_api = api.post(
            "/api/v1/allocations/preferences/",
            {"team_id": str(team.id), "problem_ids": [str(p2.id), str(p1.id)]},
            format="json",
        )
        assert pref_api.status_code == 200

        # Coordinator runs console preview + live commit + manual override UI
        client.force_login(coord)
        assert client.get(reverse("allocations:console")).status_code == 200
        preview_resp = client.post(
            reverse("allocations:console"),
            data={
                "academic_year": "2026-2027",
                "dry_run": "on",
                "allow_unranked_fallback": "on",
            },
        )
        assert preview_resp.status_code == 200
        assert ProjectAllocation.objects.count() == 0

        commit_resp = client.post(
            reverse("allocations:console"),
            data={"academic_year": "2026-2027", "allow_unranked_fallback": "on"},
        )
        assert commit_resp.status_code == 200
        alloc = ProjectAllocation.objects.get(team=team)
        assert alloc.problem_statement_id == p2.id

        assert client.get(reverse("allocations:adjust", args=[alloc.id])).status_code == 200
        adj_resp = client.post(
            reverse("allocations:adjust", args=[alloc.id]),
            data={
                "new_problem_id": str(p1.id),
                "new_supervisor_id": str(sup.id),
                "notes": "UI swap",
            },
        )
        assert adj_resp.status_code == 302
        alloc.refresh_from_db()
        assert alloc.problem_statement_id == p1.id
        assert alloc.supervisor_id == sup.id


class TestAllocationAtomicity(TransactionTestCase):
    def test_allocation_commit_rolls_back_atomically_on_mid_commit_failure(self):
        inst = InstitutionFactory()
        coord = UserFactory(institution=inst, role=ROLE_COORDINATOR)
        s1 = UserFactory(institution=inst, role=ROLE_STUDENT, department="CSE")
        s2 = UserFactory(institution=inst, role=ROLE_STUDENT, department="CSE")
        team = _create_forming_team(inst, s1, s2, "Rollback Team")
        problem = ProblemStatementFactory(
            institution=inst,
            academic_year="2026-2027",
            status=ProblemStatement.Status.PUBLISHED,
        )
        submit_preferences(team_id=team.id, actor=s1, problem_ids_in_order=[problem.id])

        with (
            patch(
                "apps.allocations.services.mark_problem_allocated",
                side_effect=RuntimeError("Simulated failure mid-commit"),
            ),
            pytest.raises(RuntimeError, match="Simulated failure"),
        ):
            run_allocation(
                institution=inst,
                actor=coord,
                academic_year="2026-2027",
                dry_run=False,
            )

        assert ProjectAllocation.objects.count() == 0
        team.refresh_from_db()
        problem.refresh_from_db()
        assert team.status == Team.Status.FORMING
        assert problem.status == ProblemStatement.Status.PUBLISHED
