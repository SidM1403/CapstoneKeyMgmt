"""Views for Authenticated Institutional Archive & Public Unauthenticated Showcase."""

from django.contrib import messages
from django.contrib.auth.mixins import LoginRequiredMixin
from django.core.cache import cache
from django.core.exceptions import PermissionDenied, ValidationError
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.utils.translation import gettext_lazy as _
from django.views import View

from apps.archive.cache import (
    SHOWCASE_CACHE_TTL_SECONDS,
    showcase_detail_cache_key,
    showcase_list_cache_key,
)
from apps.archive.forms import ArchiveProjectForm, ShowcasePermissionForm
from apps.archive.models import ArchiveEntry
from apps.archive.permissions import ARCHIVE_GOVERNANCE_ROLES, can_archive_allocation
from apps.archive.selectors import get_institutional_archive_queryset, get_public_showcase_queryset
from apps.archive.services import (
    archive_project,
    serialize_public_showcase_entry,
    set_showcase_permission,
)
from apps.common.permissions import RoleRequiredMixin, user_has_any_role
from apps.common.services import get_client_ip


def _fmt_err(exc: Exception) -> str:
    return "; ".join(exc.messages) if hasattr(exc, "messages") else str(exc)


class ArchiveListView(LoginRequiredMixin, View):
    def get(self, request):
        query = request.GET.get("q", "")
        department = request.GET.get("department", "")
        entries = get_institutional_archive_queryset(
            institution_id=request.user.institution_id,
            query=query,
            department=department,
        )
        return render(
            request,
            "archive/archive_list.html",
            {
                "entries": entries,
                "query": query,
                "department": department,
                "can_govern": user_has_any_role(request.user, ARCHIVE_GOVERNANCE_ROLES),
            },
        )


class ArchiveDetailView(LoginRequiredMixin, View):
    def get(self, request, pk):
        entry = get_object_or_404(
            ArchiveEntry.objects.for_institution(request.user.institution_id).select_related(
                "allocation",
                "allocation__team",
                "allocation__problem_statement",
                "showcase_permission",
            ),
            pk=pk,
        )
        can_govern = user_has_any_role(request.user, ARCHIVE_GOVERNANCE_ROLES)
        perm = getattr(entry, "showcase_permission", None)
        perm_form = (
            ShowcasePermissionForm(
                initial={
                    "is_public": perm.is_public if perm else False,
                    "restricted_fields": perm.restricted_fields if perm else [],
                }
            )
            if can_govern
            else None
        )
        return render(
            request,
            "archive/archive_detail.html",
            {"entry": entry, "can_govern": can_govern, "perm_form": perm_form},
        )


class ArchiveCreateView(LoginRequiredMixin, View):
    def get(self, request, allocation_id):
        if not can_archive_allocation(request.user, allocation_id):
            raise PermissionDenied("You are not authorized to archive this project.")
        return render(
            request,
            "archive/archive_create.html",
            {"form": ArchiveProjectForm(), "allocation_id": allocation_id},
        )

    def post(self, request, allocation_id):
        form = ArchiveProjectForm(request.POST, request.FILES)
        if not form.is_valid():
            return render(
                request,
                "archive/archive_create.html",
                {"form": form, "allocation_id": allocation_id},
            )
        try:
            entry = archive_project(
                allocation_id=allocation_id,
                actor=request.user,
                abstract=form.cleaned_data["abstract"],
                keywords=form.cleaned_data["keywords"],
                repository_url=form.cleaned_data["repository_url"],
                final_report=form.cleaned_data.get("final_report"),
                outcomes=form.cleaned_data["outcomes_json"],
                ip_address=get_client_ip(request),
            )
            messages.success(request, _("Project archived successfully."))
            return redirect("archive:detail", pk=entry.id)
        except (ValidationError, PermissionDenied) as exc:
            if isinstance(exc, PermissionDenied):
                raise
            messages.error(request, _fmt_err(exc))
            return render(
                request,
                "archive/archive_create.html",
                {"form": form, "allocation_id": allocation_id},
            )


class ShowcasePermissionUpdateView(RoleRequiredMixin, View):
    required_roles = ARCHIVE_GOVERNANCE_ROLES

    def post(self, request, pk):
        form = ShowcasePermissionForm(request.POST)
        if not form.is_valid():
            messages.error(request, _("Invalid showcase permission input."))
            return redirect("archive:detail", pk=pk)
        try:
            set_showcase_permission(
                archive_entry_id=pk,
                coordinator=request.user,
                is_public=form.cleaned_data["is_public"],
                restricted_fields=form.cleaned_data["restricted_fields"],
                ip_address=get_client_ip(request),
            )
            messages.success(request, _("Showcase publication policy updated."))
        except (ValidationError, PermissionDenied) as exc:
            if isinstance(exc, PermissionDenied):
                raise
            messages.error(request, _fmt_err(exc))
        return redirect("archive:detail", pk=pk)


class PublicShowcaseListView(View):
    """Unauthenticated public project showcase cached via versioned keys."""

    def get(self, request):
        query = request.GET.get("q", "")
        department = request.GET.get("department", "")
        key = showcase_list_cache_key(query=query, department=department)
        items = cache.get(key)
        if items is None:
            qs = get_public_showcase_queryset(query=query, department=department)
            items = [serialize_public_showcase_entry(entry) for entry in qs]
            cache.set(key, items, timeout=SHOWCASE_CACHE_TTL_SECONDS)
        return render(
            request,
            "archive/showcase_list.html",
            {"items": items, "query": query, "department": department},
        )


class PublicShowcaseDetailView(View):
    """Public single-project showcase detail; strictly 404 unless is_public=True."""

    def get(self, request, pk):
        key = showcase_detail_cache_key(pk)
        item = cache.get(key)
        if item is None:
            entry = get_public_showcase_queryset().filter(pk=pk).first()
            if entry is None:
                raise Http404("Public showcase project not found.")
            item = serialize_public_showcase_entry(entry)
            cache.set(key, item, timeout=SHOWCASE_CACHE_TTL_SECONDS)
        return render(request, "archive/showcase_detail.html", {"item": item})
