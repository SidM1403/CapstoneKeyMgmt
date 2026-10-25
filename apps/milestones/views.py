"""Thin CBVs and HTMX endpoints for Milestone Board and Deliverable Uploads."""

from django.contrib import messages
from django.core.exceptions import PermissionDenied, ValidationError
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.utils.translation import gettext_lazy as _
from django.views import View

from apps.accounts.roles import ROLE_ADMIN, ROLE_COORDINATOR, ROLE_STUDENT, ROLE_SUPERVISOR
from apps.allocations.selectors import get_allocations_for_user
from apps.common.permissions import RoleRequiredMixin, user_has_any_role
from apps.common.services import get_client_ip
from apps.common.storage import build_protected_file_response
from apps.milestones.forms import ApplyTemplateForm, DeliverableSubmitForm, MilestoneCreateForm
from apps.milestones.models import Deliverable, DeliverableVersion, Milestone
from apps.milestones.permissions import (
    MILESTONE_MANAGER_ROLES,
    MILESTONE_VIEW_ROLES,
    can_user_view_allocation_artifacts,
)
from apps.milestones.selectors import (
    get_active_templates_for_institution,
    get_visible_milestones_for_user,
)
from apps.milestones.services import (
    apply_template_to_allocation,
    approve_milestone,
    create_milestone,
    get_authorized_download_url,
    submit_deliverable_version,
)


class MilestoneBoardView(RoleRequiredMixin, View):
    """HTMX-enabled milestone timeline and deliverable submission board."""

    required_roles = MILESTONE_VIEW_ROLES

    def get(self, request):
        status_filter = request.GET.get("status", "")
        allocation_filter = request.GET.get("allocation", "")
        milestones = get_visible_milestones_for_user(
            request.user,
            allocation_id=allocation_filter or None,
            status_filter=status_filter,
        )
        context = {
            "milestones": milestones,
            "status_filter": status_filter,
            "can_manage": user_has_any_role(request.user, MILESTONE_MANAGER_ROLES),
            "is_student": user_has_any_role(request.user, (ROLE_STUDENT,)),
            "upload_form": DeliverableSubmitForm(),
        }
        if request.headers.get("HX-Request") == "true":
            return render(request, "milestones/partials/_milestone_list.html", context)
        return render(request, "milestones/milestone_board.html", context)


class MilestoneApplyTemplateView(RoleRequiredMixin, View):
    """Allows Coordinators/Supervisors to instantiate a programme template on an allocation."""

    required_roles = (ROLE_COORDINATOR, ROLE_ADMIN, ROLE_SUPERVISOR)

    def _build_form(self, request, data=None):
        allocations = get_allocations_for_user(request.user)
        templates = get_active_templates_for_institution(request.institution.id)
        return ApplyTemplateForm(
            data,
            allocation_choices=[
                (str(a.id), f"{a.team.name} — {a.problem_statement.title}") for a in allocations
            ],
            template_choices=[(str(t.id), f"{t.programme}: {t.name}") for t in templates],
        )

    def get(self, request):
        return render(
            request,
            "milestones/apply_template.html",
            {"form": self._build_form(request)},
        )

    def post(self, request):
        form = self._build_form(request, data=request.POST)
        if not form.is_valid():
            return render(request, "milestones/apply_template.html", {"form": form})
        try:
            created = apply_template_to_allocation(
                allocation_id=form.cleaned_data["allocation_id"],
                template_id=form.cleaned_data["template_id"],
                start_date=form.cleaned_data["start_date"],
                actor=request.user,
                ip_address=get_client_ip(request),
            )
            messages.success(
                request,
                _("Created %(count)s milestones from template.") % {"count": len(created)},
            )
            return redirect("milestones:board")
        except (ValidationError, PermissionDenied) as exc:
            messages.error(
                request, "; ".join(exc.messages) if hasattr(exc, "messages") else str(exc)
            )
            return render(request, "milestones/apply_template.html", {"form": form})


class MilestoneCreateView(RoleRequiredMixin, View):
    """Creates a custom milestone and deliverable slot."""

    required_roles = MILESTONE_MANAGER_ROLES

    def _build_form(self, request, data=None):
        allocations = get_allocations_for_user(request.user)
        return MilestoneCreateForm(
            data,
            allocation_choices=[
                (str(a.id), f"{a.team.name} — {a.problem_statement.title}") for a in allocations
            ],
        )

    def get(self, request):
        return render(
            request,
            "milestones/create_milestone.html",
            {"form": self._build_form(request)},
        )

    def post(self, request):
        form = self._build_form(request, data=request.POST)
        if not form.is_valid():
            return render(request, "milestones/create_milestone.html", {"form": form})
        try:
            create_milestone(
                allocation_id=form.cleaned_data["allocation_id"],
                title=form.cleaned_data["title"],
                description=form.cleaned_data["description"],
                due_date=form.cleaned_data["due_date"],
                actor=request.user,
                deliverable_specs=[
                    {
                        "title": form.cleaned_data["deliverable_title"],
                        "deliverable_type": form.cleaned_data["deliverable_type"],
                    }
                ],
                ip_address=get_client_ip(request),
            )
            messages.success(request, _("Milestone created."))
            return redirect("milestones:board")
        except (ValidationError, PermissionDenied) as exc:
            messages.error(
                request, "; ".join(exc.messages) if hasattr(exc, "messages") else str(exc)
            )
            return render(request, "milestones/create_milestone.html", {"form": form})


class DeliverableSubmitView(RoleRequiredMixin, View):
    """Handles multipart deliverable file uploads for allocated team members."""

    required_roles = (ROLE_STUDENT,)

    def post(self, request, pk):
        deliverable = get_object_or_404(Deliverable, id=pk, institution=request.institution)
        form = DeliverableSubmitForm(request.POST, request.FILES)
        if not form.is_valid():
            messages.error(request, _("Please attach a valid file."))
            return redirect("milestones:board")
        try:
            version = submit_deliverable_version(
                deliverable_id=deliverable.id,
                user=request.user,
                uploaded_file=form.cleaned_data["file"],
                ip_address=get_client_ip(request),
            )
            messages.success(
                request,
                _("Submitted %(title)s v%(ver)s successfully.")
                % {"title": deliverable.title, "ver": version.version_number},
            )
        except (ValidationError, PermissionDenied) as exc:
            messages.error(
                request, "; ".join(exc.messages) if hasattr(exc, "messages") else str(exc)
            )
        return redirect("milestones:board")


class MilestoneApproveView(RoleRequiredMixin, View):
    """Allows assigned supervisor or coordinator/admin to approve a milestone."""

    required_roles = MILESTONE_MANAGER_ROLES

    def post(self, request, pk):
        milestone = get_object_or_404(Milestone, id=pk, institution=request.institution)
        try:
            approve_milestone(
                milestone_id=milestone.id,
                actor=request.user,
                ip_address=get_client_ip(request),
            )
            messages.success(
                request, _("Milestone '%(title)s' approved.") % {"title": milestone.title}
            )
        except (ValidationError, PermissionDenied) as exc:
            messages.error(
                request, "; ".join(exc.messages) if hasattr(exc, "messages") else str(exc)
            )
        return redirect("milestones:board")


class DeliverableVersionDownloadView(RoleRequiredMixin, View):
    """Authorizes access and redirects to pre-signed S3 URL or streams protected file."""

    required_roles = MILESTONE_VIEW_ROLES

    def get(self, request, pk):
        version_obj = (
            DeliverableVersion.objects.for_institution(request.institution)
            .select_related("deliverable", "deliverable__milestone")
            .filter(id=pk)
            .first()
        )
        if version_obj is None:
            raise Http404("Deliverable version not found.")

        if not can_user_view_allocation_artifacts(
            request.user, version_obj.deliverable.milestone.allocation_id
        ):
            raise PermissionDenied("You are not authorized to download this file.")

        version, remote_url = get_authorized_download_url(
            version_id=version_obj.id,
            user=request.user,
            ip_address=get_client_ip(request),
        )
        if remote_url:
            from django.http import HttpResponseRedirect

            return HttpResponseRedirect(remote_url)
        return build_protected_file_response(version.file, version.original_filename)
