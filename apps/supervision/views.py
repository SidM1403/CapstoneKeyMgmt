"""Thin CBVs for Supervision Meeting Logs and Async Repository Linkage."""

from django.contrib import messages
from django.core.exceptions import PermissionDenied, ValidationError
from django.shortcuts import get_object_or_404, redirect, render
from django.utils.translation import gettext_lazy as _
from django.views import View

from apps.accounts.roles import ROLE_ADMIN, ROLE_COORDINATOR, ROLE_SUPERVISOR
from apps.allocations.selectors import get_allocations_for_user
from apps.common.permissions import RoleRequiredMixin, user_has_any_role
from apps.common.services import get_client_ip
from apps.supervision.forms import (
    MeetingNotesForm,
    MeetingScheduleForm,
    RepositoryLinkForm,
    SupervisorFeedbackForm,
)
from apps.supervision.models import MeetingLog
from apps.supervision.permissions import SUPERVISION_VIEW_ROLES
from apps.supervision.selectors import (
    get_visible_meetings_for_user,
    get_visible_repo_links_for_user,
)
from apps.supervision.services import (
    link_repository,
    record_meeting_notes,
    schedule_meeting,
    submit_supervisor_feedback,
)


class SupervisionDashboardView(RoleRequiredMixin, View):
    """Unified supervision workspace for meeting logs, feedback, and Git links."""

    required_roles = SUPERVISION_VIEW_ROLES

    def _allocation_choices(self, request):
        allocations = get_allocations_for_user(request.user)
        return [(str(a.id), f"{a.team.name} — {a.problem_statement.title}") for a in allocations]

    def get(self, request):
        choices = self._allocation_choices(request)
        context = {
            "meetings": get_visible_meetings_for_user(request.user),
            "repo_links": get_visible_repo_links_for_user(request.user),
            "schedule_form": MeetingScheduleForm(allocation_choices=choices),
            "repo_form": RepositoryLinkForm(allocation_choices=choices),
            "notes_form": MeetingNotesForm(),
            "feedback_form": SupervisorFeedbackForm(),
            "can_give_feedback": user_has_any_role(
                request.user, (ROLE_SUPERVISOR, ROLE_COORDINATOR, ROLE_ADMIN)
            ),
        }
        return render(request, "supervision/supervision_dashboard.html", context)


class MeetingScheduleView(RoleRequiredMixin, View):
    required_roles = SUPERVISION_VIEW_ROLES

    def post(self, request):
        allocations = get_allocations_for_user(request.user)
        choices = [(str(a.id), f"{a.team.name} — {a.problem_statement.title}") for a in allocations]
        form = MeetingScheduleForm(request.POST, allocation_choices=choices)
        if not form.is_valid():
            messages.error(request, _("Please enter a valid meeting schedule."))
            return redirect("supervision:dashboard")
        try:
            schedule_meeting(
                allocation_id=form.cleaned_data["allocation_id"],
                actor=request.user,
                scheduled_at=form.cleaned_data["scheduled_at"],
                agenda=form.cleaned_data["agenda"],
                ip_address=get_client_ip(request),
            )
            messages.success(request, _("Supervision meeting scheduled."))
        except (ValidationError, PermissionDenied) as exc:
            messages.error(
                request, "; ".join(exc.messages) if hasattr(exc, "messages") else str(exc)
            )
        return redirect("supervision:dashboard")


class MeetingNotesView(RoleRequiredMixin, View):
    required_roles = SUPERVISION_VIEW_ROLES

    def post(self, request, pk):
        meeting = get_object_or_404(MeetingLog, id=pk, institution=request.institution)
        form = MeetingNotesForm(request.POST)
        if not form.is_valid():
            messages.error(request, _("Please provide meeting notes."))
            return redirect("supervision:dashboard")
        items = [
            line.strip()
            for line in form.cleaned_data["action_items_text"].splitlines()
            if line.strip()
        ]
        try:
            record_meeting_notes(
                meeting_id=meeting.id,
                actor=request.user,
                notes=form.cleaned_data["notes"],
                action_items=items,
                status=form.cleaned_data["status"],
                ip_address=get_client_ip(request),
            )
            messages.success(request, _("Meeting notes recorded."))
        except (ValidationError, PermissionDenied) as exc:
            messages.error(
                request, "; ".join(exc.messages) if hasattr(exc, "messages") else str(exc)
            )
        return redirect("supervision:dashboard")


class MeetingFeedbackView(RoleRequiredMixin, View):
    required_roles = (ROLE_SUPERVISOR, ROLE_COORDINATOR, ROLE_ADMIN)

    def post(self, request, pk):
        meeting = get_object_or_404(MeetingLog, id=pk, institution=request.institution)
        form = SupervisorFeedbackForm(request.POST)
        if not form.is_valid():
            messages.error(request, _("Please provide supervisor feedback."))
            return redirect("supervision:dashboard")
        try:
            submit_supervisor_feedback(
                meeting_id=meeting.id,
                supervisor=request.user,
                feedback=form.cleaned_data["supervisor_feedback"],
                ip_address=get_client_ip(request),
            )
            messages.success(request, _("Supervisor feedback saved."))
        except (ValidationError, PermissionDenied) as exc:
            messages.error(
                request, "; ".join(exc.messages) if hasattr(exc, "messages") else str(exc)
            )
        return redirect("supervision:dashboard")


class RepositoryLinkView(RoleRequiredMixin, View):
    required_roles = SUPERVISION_VIEW_ROLES

    def post(self, request):
        allocations = get_allocations_for_user(request.user)
        choices = [(str(a.id), f"{a.team.name} — {a.problem_statement.title}") for a in allocations]
        form = RepositoryLinkForm(request.POST, allocation_choices=choices)
        if not form.is_valid():
            messages.error(request, _("Please provide a valid repository URL."))
            return redirect("supervision:dashboard")
        try:
            link_repository(
                allocation_id=form.cleaned_data["allocation_id"],
                actor=request.user,
                provider=form.cleaned_data["provider"],
                repo_url=form.cleaned_data["repo_url"],
                access_token=form.cleaned_data.get("access_token", ""),
                ip_address=get_client_ip(request),
            )
            messages.success(request, _("Repository linked and sync queued."))
        except (ValidationError, PermissionDenied) as exc:
            messages.error(
                request, "; ".join(exc.messages) if hasattr(exc, "messages") else str(exc)
            )
        return redirect("supervision:dashboard")
