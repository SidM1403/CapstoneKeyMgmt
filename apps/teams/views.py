"""Thin CBVs and HTMX endpoints for Team Formation."""

from django.contrib import messages
from django.core.exceptions import PermissionDenied, ValidationError
from django.shortcuts import get_object_or_404, redirect, render
from django.utils.translation import gettext_lazy as _
from django.views import View

from apps.accounts.roles import ROLE_ADMIN, ROLE_COORDINATOR, ROLE_STUDENT
from apps.accounts.services import get_user_in_institution
from apps.common.permissions import RoleRequiredMixin, user_has_any_role
from apps.common.services import get_client_ip
from apps.teams.forms import TeamCreateForm, TeamInviteForm
from apps.teams.models import Team, TeamInvitation
from apps.teams.permissions import TEAM_VIEW_ROLES
from apps.teams.selectors import (
    get_active_team_for_student,
    get_invitable_students_for_team,
    get_invitations_for_team,
    get_pending_invitations_for_student,
    get_visible_teams_for_user,
)
from apps.teams.services import (
    create_team,
    invite_student,
    lock_team,
    remove_member,
    respond_invitation,
)


def _render_invitations_partial(request):
    return render(
        request,
        "teams/partials/_invitations_list.html",
        {"pending_invitations": get_pending_invitations_for_student(request.user)},
    )


class TeamDashboardView(RoleRequiredMixin, View):
    """Main team workspace: active team roster, invites, or coordinator team directory."""

    required_roles = TEAM_VIEW_ROLES

    def get(self, request):
        active_team = get_active_team_for_student(request.user)
        pending_invitations = get_pending_invitations_for_student(request.user)
        visible_teams = get_visible_teams_for_user(request.user)

        invite_form = None
        team_invitations = []
        active_memberships = []
        if active_team is not None:
            active_memberships = active_team.memberships.filter(is_active=True).select_related(
                "student"
            )
            if (
                active_team.leader_id == request.user.id
                and active_team.status == Team.Status.FORMING
            ):
                invite_form = TeamInviteForm(
                    eligible_students=get_invitable_students_for_team(active_team)
                )
            team_invitations = get_invitations_for_team(active_team)

        context = {
            "active_team": active_team,
            "active_memberships": active_memberships,
            "pending_invitations": pending_invitations,
            "team_invitations": team_invitations,
            "invite_form": invite_form,
            "visible_teams": visible_teams,
            "is_coordinator": user_has_any_role(request.user, (ROLE_COORDINATOR, ROLE_ADMIN)),
            "is_student": user_has_any_role(request.user, (ROLE_STUDENT,)),
        }
        return render(request, "teams/team_dashboard.html", context)


class TeamCreateView(RoleRequiredMixin, View):
    """Allows a student without an active team to form a new capstone team."""

    required_roles = (ROLE_STUDENT,)

    def get(self, request):
        return render(request, "teams/team_create.html", {"form": TeamCreateForm()})

    def post(self, request):
        form = TeamCreateForm(request.POST)
        if not form.is_valid():
            return render(request, "teams/team_create.html", {"form": form})
        try:
            team = create_team(
                institution=request.institution,
                leader=request.user,
                name=form.cleaned_data["name"],
                academic_year=form.cleaned_data["academic_year"],
                ip_address=get_client_ip(request),
            )
        except (ValidationError, PermissionDenied) as exc:
            messages.error(
                request, "; ".join(exc.messages) if hasattr(exc, "messages") else str(exc)
            )
            return render(request, "teams/team_create.html", {"form": form})
        messages.success(request, _("Team '%(name)s' created.") % {"name": team.name})
        return redirect("teams:dashboard")


class TeamInviteView(RoleRequiredMixin, View):
    """Sends a team invitation from the team leader to an eligible student."""

    required_roles = (ROLE_STUDENT,)

    def post(self, request, pk):
        team = get_object_or_404(Team, id=pk, institution=request.institution)
        eligible = get_invitable_students_for_team(team)
        form = TeamInviteForm(request.POST, eligible_students=eligible)
        if not form.is_valid():
            messages.error(request, _("Please select a valid student to invite."))
            return redirect("teams:dashboard")

        invitee = get_user_in_institution(
            user_id=form.cleaned_data["invitee_id"],
            institution_id=request.institution.id,
        )
        if invitee is None:
            messages.error(request, _("Selected student was not found in your institution."))
            return redirect("teams:dashboard")

        try:
            invite_student(
                team=team,
                invited_by=request.user,
                invitee=invitee,
                ip_address=get_client_ip(request),
            )
            messages.success(
                request,
                _("Invitation sent to %(student)s.")
                % {"student": invitee.get_full_name() or invitee.username},
            )
        except (ValidationError, PermissionDenied) as exc:
            messages.error(
                request, "; ".join(exc.messages) if hasattr(exc, "messages") else str(exc)
            )
        return redirect("teams:dashboard")


class TeamInvitationRespondView(RoleRequiredMixin, View):
    """Handles student accept/decline actions on a pending invitation (supports HTMX)."""

    required_roles = (ROLE_STUDENT,)

    def post(self, request, pk):
        action = request.POST.get("action", "")
        if action not in ("accept", "decline"):
            messages.error(request, _("Invalid invitation action."))
            return redirect("teams:dashboard")

        try:
            respond_invitation(
                invitation_id=pk,
                student=request.user,
                accept=(action == "accept"),
                ip_address=get_client_ip(request),
            )
            messages.success(
                request,
                _("Invitation accepted.") if action == "accept" else _("Invitation declined."),
            )
        except TeamInvitation.DoesNotExist:
            messages.error(request, _("Invitation not found."))
        except (ValidationError, PermissionDenied) as exc:
            messages.error(
                request, "; ".join(exc.messages) if hasattr(exc, "messages") else str(exc)
            )

        if request.headers.get("HX-Request") == "true" and action == "decline":
            return _render_invitations_partial(request)
        return redirect("teams:dashboard")


class TeamRemoveMemberView(RoleRequiredMixin, View):
    """Removes a member from a forming team (leader, self, or coordinator)."""

    required_roles = (ROLE_STUDENT, ROLE_COORDINATOR, ROLE_ADMIN)

    def post(self, request, pk, student_id):
        team = get_object_or_404(Team, id=pk, institution=request.institution)
        target = get_user_in_institution(user_id=student_id, institution_id=request.institution.id)
        if target is None:
            messages.error(request, _("Student not found."))
            return redirect("teams:dashboard")
        try:
            remove_member(
                team=team,
                actor=request.user,
                target_student=target,
                ip_address=get_client_ip(request),
            )
            messages.success(request, _("Team membership updated."))
        except (ValidationError, PermissionDenied) as exc:
            messages.error(
                request, "; ".join(exc.messages) if hasattr(exc, "messages") else str(exc)
            )
        return redirect("teams:dashboard")


class TeamLockView(RoleRequiredMixin, View):
    """Coordinator/Admin manual team lock action."""

    required_roles = (ROLE_COORDINATOR, ROLE_ADMIN)

    def post(self, request, pk):
        team = get_object_or_404(Team, id=pk, institution=request.institution)
        try:
            lock_team(team=team, actor=request.user, ip_address=get_client_ip(request))
            messages.success(request, _("Team '%(name)s' has been locked.") % {"name": team.name})
        except (ValidationError, PermissionDenied) as exc:
            messages.error(
                request, "; ".join(exc.messages) if hasattr(exc, "messages") else str(exc)
            )
        return redirect("teams:dashboard")
