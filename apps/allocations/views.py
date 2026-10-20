"""Thin CBVs for Team Project Preferences and Allocation Engine Console."""

import uuid

from django.contrib import messages
from django.core.exceptions import PermissionDenied, ValidationError
from django.shortcuts import get_object_or_404, redirect, render
from django.utils.translation import gettext_lazy as _
from django.views import View

from apps.accounts.roles import ROLE_ADMIN, ROLE_COORDINATOR, ROLE_STUDENT
from apps.accounts.services import get_supervisor_dtos
from apps.allocations.forms import AdjustAllocationForm, RunAllocationForm
from apps.allocations.models import ProjectAllocation
from apps.allocations.permissions import ALLOCATION_ADMIN_ROLES, ALLOCATION_VIEW_ROLES
from apps.allocations.selectors import get_allocations_for_user, get_preferences_for_team
from apps.allocations.services import adjust_allocation, run_allocation, submit_preferences
from apps.common.permissions import RoleRequiredMixin, user_has_any_role
from apps.common.services import get_client_ip
from apps.problems.services import get_published_problems_for_allocation
from apps.teams.selectors import get_active_team_for_student


class AllocationListView(RoleRequiredMixin, View):
    """Lists active project allocations visible to the logged-in user."""

    required_roles = ALLOCATION_VIEW_ROLES

    def get(self, request):
        allocations = get_allocations_for_user(request.user)
        return render(
            request,
            "allocations/allocation_list.html",
            {
                "allocations": allocations,
                "is_coordinator": user_has_any_role(request.user, ALLOCATION_ADMIN_ROLES),
                "is_student": user_has_any_role(request.user, (ROLE_STUDENT,)),
            },
        )


class PreferenceSubmitView(RoleRequiredMixin, View):
    """Allows a team leader to rank published problems for their active team."""

    required_roles = (ROLE_STUDENT,)

    def get(self, request):
        team = get_active_team_for_student(request.user)
        problems = []
        existing_prefs = []
        if team is not None:
            problems = get_published_problems_for_allocation(
                institution_id=request.institution.id,
                academic_year=team.academic_year,
            )
            existing_prefs = list(get_preferences_for_team(team.id, request.institution.id))
        rank_map = {p.problem_statement_id: p.rank for p in existing_prefs}
        problem_rows = [(problem, rank_map.get(problem.id, "")) for problem in problems]
        return render(
            request,
            "allocations/preferences.html",
            {
                "team": team,
                "problem_rows": problem_rows,
                "existing_prefs": existing_prefs,
            },
        )

    def post(self, request):
        team = get_active_team_for_student(request.user)
        if team is None:
            messages.error(request, _("You must belong to an active team first."))
            return redirect("teams:dashboard")

        problems = get_published_problems_for_allocation(
            institution_id=request.institution.id,
            academic_year=team.academic_year,
        )
        ranked_pairs: list[tuple[int, uuid.UUID]] = []
        for problem in problems:
            raw_rank = request.POST.get(f"rank_{problem.id}", "").strip()
            if raw_rank:
                try:
                    rank_val = int(raw_rank)
                except ValueError:
                    messages.error(request, _("Ranks must be positive integers."))
                    return redirect("allocations:preferences")
                if rank_val < 1:
                    messages.error(request, _("Ranks must start at 1."))
                    return redirect("allocations:preferences")
                ranked_pairs.append((rank_val, problem.id))

        ranked_pairs.sort(key=lambda item: item[0])
        ordered_ids = [pid for _, pid in ranked_pairs]
        try:
            submit_preferences(
                team_id=team.id,
                actor=request.user,
                problem_ids_in_order=ordered_ids,
                ip_address=get_client_ip(request),
            )
            messages.success(request, _("Team project preferences saved."))
        except (ValidationError, PermissionDenied) as exc:
            messages.error(
                request, "; ".join(exc.messages) if hasattr(exc, "messages") else str(exc)
            )
        return redirect("allocations:preferences")


class AllocationConsoleView(RoleRequiredMixin, View):
    """Coordinator console to run dry-run previews and commit allocations."""

    required_roles = (ROLE_COORDINATOR, ROLE_ADMIN)

    def get(self, request):
        form = RunAllocationForm()
        allocations = get_allocations_for_user(request.user)
        return render(
            request,
            "allocations/run_console.html",
            {"form": form, "report": None, "allocations": allocations},
        )

    def post(self, request):
        form = RunAllocationForm(request.POST)
        report = None
        if form.is_valid():
            try:
                report = run_allocation(
                    institution=request.institution,
                    actor=request.user,
                    academic_year=form.cleaned_data["academic_year"],
                    dry_run=form.cleaned_data["dry_run"],
                    allow_unranked_fallback=form.cleaned_data["allow_unranked_fallback"],
                    ip_address=get_client_ip(request),
                )
                if report.dry_run:
                    messages.info(
                        request,
                        _("Dry-run preview completed: %(count)s tentative matches generated.")
                        % {"count": report.assigned_count},
                    )
                else:
                    messages.success(
                        request,
                        _("Allocation committed: %(count)s teams assigned.")
                        % {"count": report.assigned_count},
                    )
            except (ValidationError, PermissionDenied) as exc:
                messages.error(
                    request, "; ".join(exc.messages) if hasattr(exc, "messages") else str(exc)
                )
        allocations = get_allocations_for_user(request.user)
        return render(
            request,
            "allocations/run_console.html",
            {"form": form, "report": report, "allocations": allocations},
        )


class AllocationAdjustView(RoleRequiredMixin, View):
    """Allows Coordinators/Admins to manually override an active allocation."""

    required_roles = (ROLE_COORDINATOR, ROLE_ADMIN)

    def _build_form(self, request, allocation: ProjectAllocation, data=None):
        published = get_published_problems_for_allocation(
            institution_id=request.institution.id,
            academic_year=allocation.academic_year,
        )
        supervisors = get_supervisor_dtos(institution_id=request.institution.id)
        return AdjustAllocationForm(
            data,
            problem_choices=[(str(p.id), p.title) for p in published],
            supervisor_choices=[
                (str(s.id), f"{s.full_name} (max {s.max_supervision_slots})") for s in supervisors
            ],
            initial={"notes": allocation.notes},
        )

    def get(self, request, pk):
        allocation = get_object_or_404(
            ProjectAllocation.objects.select_related("team", "problem_statement", "supervisor"),
            id=pk,
            institution=request.institution,
        )
        form = self._build_form(request, allocation)
        return render(
            request,
            "allocations/adjust_form.html",
            {"allocation": allocation, "form": form},
        )

    def post(self, request, pk):
        allocation = get_object_or_404(ProjectAllocation, id=pk, institution=request.institution)
        form = self._build_form(request, allocation, data=request.POST)
        if not form.is_valid():
            return render(
                request,
                "allocations/adjust_form.html",
                {"allocation": allocation, "form": form},
            )
        try:
            adjust_allocation(
                allocation_id=allocation.id,
                actor=request.user,
                new_problem_id=form.cleaned_data.get("new_problem_id"),
                new_supervisor_id=form.cleaned_data.get("new_supervisor_id"),
                notes=form.cleaned_data.get("notes", ""),
                ip_address=get_client_ip(request),
            )
            messages.success(request, _("Allocation updated successfully."))
            return redirect("allocations:console")
        except (ValidationError, PermissionDenied) as exc:
            messages.error(
                request, "; ".join(exc.messages) if hasattr(exc, "messages") else str(exc)
            )
            return render(
                request,
                "allocations/adjust_form.html",
                {"allocation": allocation, "form": form},
            )
