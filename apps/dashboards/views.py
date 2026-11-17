"""Role-gated Analytics Dashboards & PDF/Excel Export Views."""

from django.core.exceptions import PermissionDenied
from django.http import HttpResponse
from django.shortcuts import render
from django.views import View

from apps.common.permissions import RoleRequiredMixin, user_has_any_role
from apps.dashboards.exports import (
    generate_evaluation_summary_pdf,
    generate_institution_excel_workbook,
    generate_sponsor_progress_digest_pdf,
)
from apps.dashboards.permissions import (
    DEPARTMENT_STAFF_ROLES,
    SPONSOR_DASHBOARD_ROLES,
    SUPERVISOR_DASHBOARD_ROLES,
    VARIANCE_ALLOWED_ROLES,
    DenySponsorsMixin,
    ExaminerVarianceAccessMixin,
    is_external_sponsor,
)
from apps.dashboards.selectors import (
    get_department_progress_metrics,
    get_examiner_variance_metrics,
    get_project_outcomes_metrics,
    get_similarity_metrics,
    get_sponsor_financial_metrics,
    get_supervisor_load_metrics,
)
from apps.sponsors.services import get_sponsor_for_user


class DepartmentDashboardView(DenySponsorsMixin, RoleRequiredMixin, View):
    required_roles = DEPARTMENT_STAFF_ROLES

    def get(self, request):
        inst_id = request.user.institution_id
        return render(
            request,
            "dashboards/department.html",
            {
                "dept_metrics": get_department_progress_metrics(institution_id=inst_id),
                "similarity_metrics": get_similarity_metrics(institution_id=inst_id),
                "outcome_metrics": get_project_outcomes_metrics(institution_id=inst_id),
                "can_view_variance": user_has_any_role(request.user, VARIANCE_ALLOWED_ROLES),
            },
        )


class SupervisorLoadDashboardView(DenySponsorsMixin, RoleRequiredMixin, View):
    required_roles = SUPERVISOR_DASHBOARD_ROLES

    def get(self, request):
        supervisors = get_supervisor_load_metrics(institution_id=request.user.institution_id)
        return render(request, "dashboards/supervisors.html", {"supervisors": supervisors})


class ExaminerVarianceDashboardView(ExaminerVarianceAccessMixin, RoleRequiredMixin, View):
    required_roles = VARIANCE_ALLOWED_ROLES

    def get(self, request):
        variance = get_examiner_variance_metrics(institution_id=request.user.institution_id)
        return render(request, "dashboards/examiner_variance.html", {"variance": variance})


class SponsorDashboardView(RoleRequiredMixin, View):
    """Grading-Firewall-safe progress & sponsorship financial dashboard."""

    required_roles = SPONSOR_DASHBOARD_ROLES

    def get(self, request):
        inst_id = request.user.institution_id
        sponsor = get_sponsor_for_user(request.user) if is_external_sponsor(request.user) else None
        return render(
            request,
            "dashboards/sponsors.html",
            {
                "dept_metrics": get_department_progress_metrics(institution_id=inst_id),
                "financial_metrics": get_sponsor_financial_metrics(
                    institution_id=inst_id,
                    sponsor_id=sponsor.id if sponsor is not None else None,
                ),
                "outcome_metrics": get_project_outcomes_metrics(institution_id=inst_id),
            },
        )


class EvaluationSummaryPdfDownloadView(DenySponsorsMixin, RoleRequiredMixin, View):
    required_roles = DEPARTMENT_STAFF_ROLES

    def get(self, request):
        pdf_bytes = generate_evaluation_summary_pdf(
            institution_id=request.user.institution_id,
            user=request.user,
        )
        resp = HttpResponse(pdf_bytes, content_type="application/pdf")
        resp["Content-Disposition"] = 'attachment; filename="evaluation-summary.pdf"'
        return resp


class SponsorDigestPdfDownloadView(RoleRequiredMixin, View):
    required_roles = SPONSOR_DASHBOARD_ROLES

    def get(self, request):
        pdf_bytes = generate_sponsor_progress_digest_pdf(
            institution_id=request.user.institution_id,
            user=request.user,
        )
        resp = HttpResponse(pdf_bytes, content_type="application/pdf")
        resp["Content-Disposition"] = 'attachment; filename="sponsor-progress-digest.pdf"'
        return resp


class InstitutionExcelDownloadView(RoleRequiredMixin, View):
    required_roles = (*DEPARTMENT_STAFF_ROLES, *SPONSOR_DASHBOARD_ROLES)

    def get(self, request):
        if not user_has_any_role(request.user, self.required_roles):
            raise PermissionDenied("Insufficient permissions for workbook export.")
        xlsx_bytes = generate_institution_excel_workbook(
            institution_id=request.user.institution_id,
            user=request.user,
        )
        resp = HttpResponse(
            xlsx_bytes,
            content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        )
        resp["Content-Disposition"] = 'attachment; filename="capstone-analytics.xlsx"'
        return resp
