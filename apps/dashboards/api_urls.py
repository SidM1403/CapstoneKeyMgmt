from django.urls import path

from apps.dashboards.api_views import (
    DepartmentOverviewAPIView,
    ExaminerVarianceAPIView,
    SponsorDigestMetricsAPIView,
)

urlpatterns = [
    path("overview/", DepartmentOverviewAPIView.as_view(), name="dashboard-api-overview"),
    path("examiner-variance/", ExaminerVarianceAPIView.as_view(), name="dashboard-api-variance"),
    path("sponsor-digest/", SponsorDigestMetricsAPIView.as_view(), name="dashboard-api-sponsor"),
]
