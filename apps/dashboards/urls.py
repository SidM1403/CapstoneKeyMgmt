from django.urls import path

from apps.dashboards.views import (
    DepartmentDashboardView,
    EvaluationSummaryPdfDownloadView,
    ExaminerVarianceDashboardView,
    InstitutionExcelDownloadView,
    SponsorDashboardView,
    SponsorDigestPdfDownloadView,
    SupervisorLoadDashboardView,
)

app_name = "dashboards"

urlpatterns = [
    path("department/", DepartmentDashboardView.as_view(), name="department"),
    path("supervisors/", SupervisorLoadDashboardView.as_view(), name="supervisors"),
    path("examiner-variance/", ExaminerVarianceDashboardView.as_view(), name="examiner_variance"),
    path("sponsors/", SponsorDashboardView.as_view(), name="sponsors"),
    path(
        "export/evaluation-pdf/", EvaluationSummaryPdfDownloadView.as_view(), name="export_eval_pdf"
    ),
    path(
        "export/sponsor-digest-pdf/",
        SponsorDigestPdfDownloadView.as_view(),
        name="export_sponsor_pdf",
    ),
    path("export/workbook/", InstitutionExcelDownloadView.as_view(), name="export_excel"),
]
