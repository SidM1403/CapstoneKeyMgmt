"""Thin CBVs and HTMX endpoints for the Coordinator/Supervisor Similarity Review Queue."""

from django.contrib import messages
from django.core.exceptions import PermissionDenied, ValidationError
from django.http import HttpResponseRedirect
from django.shortcuts import redirect, render
from django.utils.translation import gettext_lazy as _
from django.views import View

from apps.common.permissions import RoleRequiredMixin, user_has_any_role
from apps.common.services import get_client_ip
from apps.common.storage import build_protected_file_response
from apps.similarity.forms import SimilarityReviewForm
from apps.similarity.permissions import (
    SIMILARITY_REVIEWER_ROLES,
    SIMILARITY_STAFF_ROLES,
    is_external_sponsor,
)
from apps.similarity.selectors import get_visible_similarity_reports_for_user
from apps.similarity.services import (
    get_authorized_report_download,
    queue_similarity_check,
    review_similarity_report,
)


class _DenySponsorSimilarityMixin(RoleRequiredMixin):
    required_roles = SIMILARITY_STAFF_ROLES

    def dispatch(self, request, *args, **kwargs):
        if request.user.is_authenticated and is_external_sponsor(request.user):
            raise PermissionDenied("External sponsors cannot access originality review queues.")
        return super().dispatch(request, *args, **kwargs)


class SimilarityQueueView(_DenySponsorSimilarityMixin, View):
    """HTMX-enabled Similarity Review Queue."""

    def get(self, request):
        filter_mode = request.GET.get("filter", "")
        reports = get_visible_similarity_reports_for_user(
            request.user,
            filter_mode=filter_mode,
        )
        context = {
            "reports": reports,
            "filter_mode": filter_mode,
            "can_review": user_has_any_role(request.user, SIMILARITY_REVIEWER_ROLES),
            "review_form": SimilarityReviewForm(),
        }
        if request.headers.get("HX-Request") == "true":
            return render(request, "similarity/partials/_report_list.html", context)
        return render(request, "similarity/review_queue.html", context)


class SimilarityTriggerCheckView(_DenySponsorSimilarityMixin, View):
    required_roles = SIMILARITY_REVIEWER_ROLES

    def post(self, request, version_id):
        try:
            queue_similarity_check(
                deliverable_version_id=version_id,
                actor=request.user,
                ip_address=get_client_ip(request),
            )
            messages.success(request, _("Similarity re-check queued."))
        except (ValidationError, PermissionDenied) as exc:
            messages.error(
                request, "; ".join(exc.messages) if hasattr(exc, "messages") else str(exc)
            )
        return redirect("similarity:queue")


class SimilarityReviewActionView(_DenySponsorSimilarityMixin, View):
    required_roles = SIMILARITY_REVIEWER_ROLES

    def post(self, request, pk):
        form = SimilarityReviewForm(request.POST)
        if not form.is_valid():
            messages.error(request, _("Invalid review submission."))
            return redirect("similarity:queue")
        try:
            review_similarity_report(
                report_id=pk,
                reviewer=request.user,
                decision=form.cleaned_data["decision"],
                notes=form.cleaned_data["notes"],
                ip_address=get_client_ip(request),
            )
            messages.success(request, _("Similarity review decision recorded."))
        except (ValidationError, PermissionDenied) as exc:
            messages.error(
                request, "; ".join(exc.messages) if hasattr(exc, "messages") else str(exc)
            )
        return redirect("similarity:queue")


class SimilarityReportDownloadView(_DenySponsorSimilarityMixin, View):
    def get(self, request, pk):
        try:
            report, remote_url = get_authorized_report_download(
                report_id=pk,
                user=request.user,
            )
        except ValidationError as exc:
            messages.error(
                request, "; ".join(exc.messages) if hasattr(exc, "messages") else str(exc)
            )
            return redirect("similarity:queue")

        if remote_url:
            return HttpResponseRedirect(remote_url)
        return build_protected_file_response(
            report.report_file,
            f"similarity_{report.id}.html",
        )
