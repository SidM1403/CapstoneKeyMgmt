"""DRF API endpoints for Department Analytics & Access-Restricted Examiner Variance."""

from drf_spectacular.utils import extend_schema
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.dashboards.permissions import (
    CanViewDepartmentDashboard,
    CanViewExaminerVariance,
    CanViewSponsorDashboard,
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
from apps.dashboards.serializers import (
    DashboardOverviewResponseSerializer,
    ExaminerVarianceMetricsSerializer,
)
from apps.sponsors.services import get_sponsor_for_user


class DepartmentOverviewAPIView(APIView):
    permission_classes = [IsAuthenticated, CanViewDepartmentDashboard]

    @extend_schema(responses=DashboardOverviewResponseSerializer)
    def get(self, request):
        inst_id = request.user.institution_id
        return Response(
            {
                "department_progress": get_department_progress_metrics(institution_id=inst_id),
                "similarity": get_similarity_metrics(institution_id=inst_id),
                "outcomes": get_project_outcomes_metrics(institution_id=inst_id),
                "supervisors": get_supervisor_load_metrics(institution_id=inst_id),
            }
        )


class ExaminerVarianceAPIView(APIView):
    permission_classes = [IsAuthenticated, CanViewExaminerVariance]

    @extend_schema(responses=ExaminerVarianceMetricsSerializer)
    def get(self, request):
        return Response(get_examiner_variance_metrics(institution_id=request.user.institution_id))


class SponsorDigestMetricsAPIView(APIView):
    permission_classes = [IsAuthenticated, CanViewSponsorDashboard]

    @extend_schema(responses={200: dict})
    def get(self, request):
        inst_id = request.user.institution_id
        sponsor = get_sponsor_for_user(request.user) if is_external_sponsor(request.user) else None
        return Response(
            {
                "department_progress": get_department_progress_metrics(institution_id=inst_id),
                "financials": get_sponsor_financial_metrics(
                    institution_id=inst_id,
                    sponsor_id=sponsor.id if sponsor is not None else None,
                ),
                "outcomes": get_project_outcomes_metrics(institution_id=inst_id),
            }
        )
