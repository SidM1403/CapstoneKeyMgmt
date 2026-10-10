"""Thin CBVs for Problem Statement Marketplace, HTMX search, and curation queue."""

from django.contrib import messages
from django.core.exceptions import PermissionDenied, ValidationError
from django.shortcuts import get_object_or_404, redirect, render
from django.utils.translation import gettext_lazy as _
from django.views import View
from django.views.generic import DetailView, ListView

from apps.accounts.roles import ROLE_ADMIN, ROLE_COORDINATOR
from apps.common.permissions import RoleRequiredMixin
from apps.common.services import get_client_ip
from apps.problems.forms import ProblemStatementForm
from apps.problems.models import ProblemStatement
from apps.problems.permissions import MARKETPLACE_VIEW_ROLES, PROBLEM_SUBMITTER_ROLES
from apps.problems.selectors import get_visible_problems_for_user, search_published_problems
from apps.problems.services import (
    approve_problem,
    create_problem,
    publish_problem,
    reject_problem,
    submit_problem,
    update_problem,
)


class ProblemMarketplaceView(RoleRequiredMixin, ListView):
    """Faceted Problem Statement Marketplace with HTMX partial rendering."""

    required_roles = MARKETPLACE_VIEW_ROLES
    template_name = "problems/problem_list.html"
    context_object_name = "problems"
    paginate_by = 20

    def get_queryset(self):
        sponsored_param = self.request.GET.get("sponsored", "")
        is_sponsored = None
        if sponsored_param == "true":
            is_sponsored = True
        elif sponsored_param == "false":
            is_sponsored = False

        return search_published_problems(
            institution=self.request.institution,
            q=self.request.GET.get("q", ""),
            department=self.request.GET.get("department", ""),
            skill=self.request.GET.get("skill", ""),
            is_sponsored=is_sponsored,
            academic_year=self.request.GET.get("academic_year", ""),
        )

    def get_template_names(self):
        if self.request.headers.get("HX-Request") == "true":
            return ["problems/partials/_problem_list.html"]
        return [self.template_name]

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        ctx["query"] = self.request.GET.get("q", "")
        ctx["department"] = self.request.GET.get("department", "")
        ctx["skill"] = self.request.GET.get("skill", "")
        ctx["sponsored"] = self.request.GET.get("sponsored", "")
        ctx["my_problems"] = ProblemStatement.objects.for_institution(
            self.request.institution
        ).filter(submitted_by=self.request.user)
        return ctx


class ProblemDetailView(RoleRequiredMixin, DetailView):
    required_roles = MARKETPLACE_VIEW_ROLES
    template_name = "problems/problem_detail.html"
    context_object_name = "problem"

    def get_queryset(self):
        return get_visible_problems_for_user(self.request.user)


class ProblemCreateView(RoleRequiredMixin, View):
    required_roles = PROBLEM_SUBMITTER_ROLES
    template_name = "problems/problem_form.html"

    def get(self, request):
        return render(request, self.template_name, {"form": ProblemStatementForm()})

    def post(self, request):
        form = ProblemStatementForm(request.POST)
        if form.is_valid():
            try:
                problem = create_problem(
                    institution=request.institution,
                    submitted_by=request.user,
                    data=form.cleaned_data,
                    ip_address=get_client_ip(request),
                )
            except (ValidationError, PermissionDenied) as exc:
                form.add_error(None, exc)
            else:
                messages.success(request, _("Draft problem statement created."))
                return redirect("problems:detail", pk=problem.pk)
        return render(request, self.template_name, {"form": form}, status=400)


class ProblemEditView(RoleRequiredMixin, View):
    required_roles = PROBLEM_SUBMITTER_ROLES
    template_name = "problems/problem_form.html"

    def get(self, request, pk):
        problem = get_object_or_404(get_visible_problems_for_user(request.user), pk=pk)
        form = ProblemStatementForm(instance=problem)
        return render(request, self.template_name, {"form": form, "problem": problem})

    def post(self, request, pk):
        problem = get_object_or_404(get_visible_problems_for_user(request.user), pk=pk)
        form = ProblemStatementForm(request.POST, instance=problem)
        if form.is_valid():
            try:
                updated = update_problem(
                    problem_id=problem.id,
                    actor=request.user,
                    data=form.cleaned_data,
                    ip_address=get_client_ip(request),
                )
            except (ValidationError, PermissionDenied) as exc:
                form.add_error(None, exc)
            else:
                messages.success(request, _("Problem statement updated."))
                return redirect("problems:detail", pk=updated.pk)
        return render(request, self.template_name, {"form": form, "problem": problem}, status=400)


class ProblemWorkflowActionView(RoleRequiredMixin, View):
    required_roles = PROBLEM_SUBMITTER_ROLES

    def post(self, request, pk, action):
        ip_addr = get_client_ip(request)
        try:
            if action == "submit":
                submit_problem(problem_id=pk, actor=request.user, ip_address=ip_addr)
                messages.success(request, _("Problem submitted for coordinator curation."))
            elif action == "approve":
                approve_problem(
                    problem_id=pk,
                    actor=request.user,
                    notes=request.POST.get("notes", ""),
                    ip_address=ip_addr,
                )
                messages.success(request, _("Problem approved."))
            elif action == "reject":
                reject_problem(
                    problem_id=pk,
                    actor=request.user,
                    notes=request.POST.get("notes", ""),
                    ip_address=ip_addr,
                )
                messages.info(request, _("Problem returned to draft with notes."))
            elif action == "publish":
                publish_problem(problem_id=pk, actor=request.user, ip_address=ip_addr)
                messages.success(request, _("Problem published to marketplace."))
            else:
                raise ValidationError("Invalid workflow action.")
        except ValidationError as exc:
            messages.error(request, "; ".join(exc.messages))
        return redirect("problems:detail", pk=pk)


class CurationQueueView(RoleRequiredMixin, ListView):
    """Coordinator/Admin queue for reviewing submitted and approved problems."""

    required_roles = (ROLE_COORDINATOR, ROLE_ADMIN)
    template_name = "problems/curation_queue.html"
    context_object_name = "problems"

    def get_queryset(self):
        return (
            ProblemStatement.objects.for_institution(self.request.institution)
            .filter(
                status__in=[
                    ProblemStatement.Status.SUBMITTED,
                    ProblemStatement.Status.APPROVED,
                ]
            )
            .select_related("submitted_by", "sponsor")
        )
