"""Tests for Team Formation models, concurrency-safe services, HTMX UI, and DRF API."""

import pytest
from django.core.exceptions import PermissionDenied, ValidationError
from django.test import TransactionTestCase
from django.urls import reverse
from rest_framework.test import APIClient

from apps.accounts.roles import ROLE_COORDINATOR, ROLE_STUDENT
from apps.accounts.tests.factories import InstitutionFactory, UserFactory
from apps.common.models import AuditLog, Notification
from apps.teams.models import Team, TeamInvitation, TeamMember
from apps.teams.services import (
    create_team,
    invite_student,
    lock_team,
    remove_member,
    respond_invitation,
)
from apps.teams.tests.factories import TeamFactory


@pytest.mark.django_db
class TestTeamServices:
    def test_single_active_team_per_student_per_year(self):
        inst = InstitutionFactory()
        student = UserFactory(institution=inst, role=ROLE_STUDENT, department="CSE")
        create_team(
            institution=inst,
            leader=student,
            name="Alpha Squad",
            academic_year="2026-2027",
        )
        with pytest.raises(ValidationError, match="already belong to an active team"):
            create_team(
                institution=inst,
                leader=student,
                name="Beta Squad",
                academic_year="2026-2027",
            )
        # Different academic year is allowed.
        team2 = create_team(
            institution=inst,
            leader=student,
            name="Alpha Next",
            academic_year="2027-2028",
        )
        assert team2.academic_year == "2027-2028"

    def test_leader_only_invite_and_cross_department_computation(self):
        inst = InstitutionFactory()
        leader = UserFactory(institution=inst, role=ROLE_STUDENT, department="CSE")
        ece_student = UserFactory(institution=inst, role=ROLE_STUDENT, department="ECE")
        cse_student = UserFactory(institution=inst, role=ROLE_STUDENT, department="CSE")

        team = create_team(
            institution=inst,
            leader=leader,
            name="Interdisciplinary",
            academic_year="2026-2027",
        )
        assert team.is_cross_department is False

        inv = invite_student(team=team, invited_by=leader, invitee=ece_student)
        assert Notification.objects.filter(recipient=ece_student, event="team_invitation").exists()

        respond_invitation(invitation_id=inv.id, student=ece_student, accept=True)
        team.refresh_from_db()
        assert team.is_cross_department is True

        # Non-leader member cannot invite another student.
        with pytest.raises(PermissionDenied):
            invite_student(team=team, invited_by=ece_student, invitee=cse_student)

        # Removing ECE member reverts is_cross_department back to False.
        remove_member(team=team, actor=leader, target_student=ece_student)
        team.refresh_from_db()
        assert team.is_cross_department is False

    def test_locked_team_cannot_be_modified(self):
        inst = InstitutionFactory()
        coord = UserFactory(institution=inst, role=ROLE_COORDINATOR)
        leader = UserFactory(institution=inst, role=ROLE_STUDENT, department="CSE")
        member = UserFactory(institution=inst, role=ROLE_STUDENT, department="CSE")
        other = UserFactory(institution=inst, role=ROLE_STUDENT, department="CSE")

        team = create_team(
            institution=inst, leader=leader, name="Lockable", academic_year="2026-2027"
        )
        inv = invite_student(team=team, invited_by=leader, invitee=member)
        respond_invitation(invitation_id=inv.id, student=member, accept=True)
        pending_inv = invite_student(team=team, invited_by=leader, invitee=other)

        lock_team(team=team, actor=coord)
        team.refresh_from_db()
        assert team.status == Team.Status.LOCKED

        with pytest.raises(ValidationError, match="locked"):
            invite_student(team=team, invited_by=leader, invitee=other)
        with pytest.raises(ValidationError, match="locked"):
            respond_invitation(invitation_id=pending_inv.id, student=other, accept=True)
        with pytest.raises(ValidationError, match="locked"):
            remove_member(team=team, actor=leader, target_student=member)

        assert AuditLog.objects.filter(institution=inst, action="team_locked").exists()


@pytest.mark.django_db
class TestTeamViewsAndAPI:
    def test_htmx_decline_returns_partial_and_drf_isolates_tenant(self, client):
        inst_a = InstitutionFactory()
        inst_b = InstitutionFactory()
        leader_a = UserFactory(institution=inst_a, role=ROLE_STUDENT, department="CSE")
        invitee_a = UserFactory(institution=inst_a, role=ROLE_STUDENT, department="ECE")
        outsider_b = UserFactory(institution=inst_b, role=ROLE_STUDENT, department="CSE")

        team_a = TeamFactory(institution=inst_a, leader=leader_a, academic_year="2026-2027")
        inv = invite_student(team=team_a, invited_by=leader_a, invitee=invitee_a)

        client.force_login(invitee_a)
        resp = client.post(
            reverse("teams:respond", args=[inv.id]),
            data={"action": "decline"},
            HTTP_HX_REQUEST="true",
        )
        assert resp.status_code == 200
        assert "pending-invitations-box" in resp.content.decode()
        inv.refresh_from_db()
        assert inv.status == TeamInvitation.Status.DECLINED

        # DRF API cross-tenant access blocked + leader invite works
        api = APIClient()
        api.force_authenticate(user=outsider_b)
        assert api.get(f"/api/v1/teams/{team_a.id}/").status_code == 404

        api.force_authenticate(user=leader_a)
        inv_resp = api.post(
            f"/api/v1/teams/{team_a.id}/invite/",
            {"invitee_id": str(invitee_a.id)},
            format="json",
        )
        assert inv_resp.status_code == 201
        new_inv_id = inv_resp.data["id"]

        api.force_authenticate(user=invitee_a)
        acc_resp = api.post(
            f"/api/v1/teams/invitations/{new_inv_id}/respond/",
            {"action": "accept"},
            format="json",
        )
        assert acc_resp.status_code == 200
        assert Team.objects.get(id=team_a.id).is_cross_department is True

    def test_team_ui_create_invite_remove_and_coordinator_lock(self, client):
        inst = InstitutionFactory()
        coord = UserFactory(institution=inst, role=ROLE_COORDINATOR)
        leader = UserFactory(institution=inst, role=ROLE_STUDENT, department="CSE")
        member = UserFactory(institution=inst, role=ROLE_STUDENT, department="MECH")

        client.force_login(leader)
        assert client.get(reverse("teams:dashboard")).status_code == 200
        assert client.get(reverse("teams:create")).status_code == 200

        create_resp = client.post(
            reverse("teams:create"),
            data={"name": "UI Builders", "academic_year": "2026-2027"},
        )
        assert create_resp.status_code == 302
        team = Team.objects.get(institution=inst, name="UI Builders")

        invite_resp = client.post(
            reverse("teams:invite", args=[team.id]),
            data={"invitee_id": str(member.id)},
        )
        assert invite_resp.status_code == 302
        inv = TeamInvitation.objects.get(team=team, invitee=member)

        client.force_login(member)
        accept_resp = client.post(
            reverse("teams:respond", args=[inv.id]),
            data={"action": "accept"},
        )
        assert accept_resp.status_code == 302
        assert client.get(reverse("teams:dashboard")).status_code == 200

        client.force_login(leader)
        assert client.get(reverse("teams:dashboard")).status_code == 200
        rem_resp = client.post(reverse("teams:remove_member", args=[team.id, member.id]))
        assert rem_resp.status_code == 302
        team.refresh_from_db()
        assert team.is_cross_department is False

        client.force_login(coord)
        lock_resp = client.post(reverse("teams:lock", args=[team.id]))
        assert lock_resp.status_code == 302
        team.refresh_from_db()
        assert team.status == Team.Status.LOCKED


class TestTeamConcurrency(TransactionTestCase):
    def test_competing_invitation_accept_enforces_single_team_invariant(self):
        inst = InstitutionFactory()
        leader1 = UserFactory(institution=inst, role=ROLE_STUDENT, department="CSE")
        leader2 = UserFactory(institution=inst, role=ROLE_STUDENT, department="ECE")
        target = UserFactory(institution=inst, role=ROLE_STUDENT, department="IT")

        team1 = create_team(
            institution=inst, leader=leader1, name="Team One", academic_year="2026-2027"
        )
        team2 = create_team(
            institution=inst, leader=leader2, name="Team Two", academic_year="2026-2027"
        )

        inv1 = invite_student(team=team1, invited_by=leader1, invitee=target)
        inv2 = invite_student(team=team2, invited_by=leader2, invitee=target)

        respond_invitation(invitation_id=inv1.id, student=target, accept=True)

        inv2.refresh_from_db()
        assert inv2.status == TeamInvitation.Status.EXPIRED

        with pytest.raises(ValidationError):
            respond_invitation(invitation_id=inv2.id, student=target, accept=True)

        assert (
            TeamMember.objects.filter(
                institution=inst,
                student=target,
                academic_year="2026-2027",
                is_active=True,
            ).count()
            == 1
        )
