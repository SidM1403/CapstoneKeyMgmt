"""DRF ViewSet for Similarity Review Queue and Async Re-Check Triggers."""

from django.core.exceptions import PermissionDenied as DjangoPermissionDenied
from django.core.exceptions import ValidationError as DjangoValidationError
from rest_framework import status, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from apps.common.permissions import IsSameInstitution, user_has_any_role
from apps.common.services import get_client_ip
from apps.common.storage import build_protected_file_response
from apps.similarity.permissions import (
    SIMILARITY_REVIEWER_ROLES,
    CanAccessSimilarityQueue,
    is_external_sponsor,
)
from apps.similarity.selectors import get_visible_similarity_reports_for_user
from apps.similarity.serializers import (
    QueueSimilarityCheckSerializer,
    ReviewSimilaritySerializer,
    SimilarityReportSerializer,
)
from apps.similarity.services import (
    get_authorized_report_download,
    queue_similarity_check,
    review_similarity_report,
)


def _raise_drf_error(exc: Exception) -> None:
    if isinstance(exc, DjangoPermissionDenied):
        raise PermissionDenied(str(exc)) from exc
    if isinstance(exc, DjangoValidationError):
        detail = exc.messages if hasattr(exc, "messages") else [str(exc)]
        raise ValidationError({"detail": detail}) from exc
    raise exc


class SimilarityReportViewSet(viewsets.ReadOnlyModelViewSet):
    serializer_class = SimilarityReportSerializer
    permission_classes = [IsAuthenticated, CanAccessSimilarityQueue, IsSameInstitution]

    def get_queryset(self):
        filter_mode = self.request.query_params.get("filter", "")
        return get_visible_similarity_reports_for_user(
            self.request.user,
            filter_mode=filter_mode,
        )

    @action(detail=False, methods=["post"])
    def check(self, request):
        if is_external_sponsor(request.user) or not user_has_any_role(
            request.user, SIMILARITY_REVIEWER_ROLES
        ):
            raise PermissionDenied(
                "Only coordinators or supervisors may trigger similarity checks."
            )

        serializer = QueueSimilarityCheckSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            report = queue_similarity_check(
                deliverable_version_id=serializer.validated_data["deliverable_version_id"],
                actor=request.user,
                threshold=serializer.validated_data.get("threshold"),
                ip_address=get_client_ip(request),
            )
        except (DjangoPermissionDenied, DjangoValidationError) as exc:
            _raise_drf_error(exc)
        report.refresh_from_db()
        return Response(SimilarityReportSerializer(report).data, status=status.HTTP_202_ACCEPTED)

    @action(detail=True, methods=["post"])
    def review(self, request, pk=None):
        report = self.get_object()
        serializer = ReviewSimilaritySerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            updated = review_similarity_report(
                report_id=report.id,
                reviewer=request.user,
                decision=serializer.validated_data["decision"],
                notes=serializer.validated_data.get("notes", ""),
                ip_address=get_client_ip(request),
            )
        except (DjangoPermissionDenied, DjangoValidationError) as exc:
            _raise_drf_error(exc)
        return Response(SimilarityReportSerializer(updated).data)

    @action(detail=True, methods=["get"])
    def download(self, request, pk=None):
        report = self.get_object()
        try:
            report_obj, remote_url = get_authorized_report_download(
                report_id=report.id,
                user=request.user,
            )
        except (DjangoPermissionDenied, DjangoValidationError) as exc:
            _raise_drf_error(exc)
        if remote_url:
            return Response({"download_url": remote_url})
        return build_protected_file_response(
            report_obj.report_file,
            f"similarity_{report_obj.id}.html",
        )
