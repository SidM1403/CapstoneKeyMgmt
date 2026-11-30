"""DRF ViewSets for Milestones, Deliverable Versions, and Authorized Downloads."""

from django.core.exceptions import PermissionDenied as DjangoPermissionDenied
from django.core.exceptions import ValidationError as DjangoValidationError
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework import status, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.parsers import FormParser, JSONParser, MultiPartParser
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from apps.common.permissions import IsSameInstitution
from apps.common.services import get_client_ip
from apps.common.storage import build_protected_file_response
from apps.milestones.models import Deliverable, DeliverableVersion
from apps.milestones.permissions import (
    CanAccessDeliverable,
    CanAccessMilestone,
    can_user_view_allocation_artifacts,
)
from apps.milestones.selectors import (
    get_visible_deliverables_for_user,
    get_visible_milestones_for_user,
)
from apps.milestones.serializers import (
    ApplyTemplateSerializer,
    DeliverableSerializer,
    DeliverableUploadSerializer,
    DeliverableVersionSerializer,
    MilestoneCreateSerializer,
    MilestoneSerializer,
)
from apps.milestones.services import (
    apply_template_to_allocation,
    approve_milestone,
    create_milestone,
    get_authorized_download_url,
    submit_deliverable_version,
)


def _raise_drf_error(exc: Exception) -> None:
    if isinstance(exc, DjangoPermissionDenied):
        raise PermissionDenied(str(exc)) from exc
    if isinstance(exc, DjangoValidationError):
        detail = exc.messages if hasattr(exc, "messages") else [str(exc)]
        raise ValidationError({"detail": detail}) from exc
    raise exc


class MilestoneViewSet(viewsets.ModelViewSet):
    serializer_class = MilestoneSerializer
    permission_classes = [IsAuthenticated, CanAccessMilestone, IsSameInstitution]
    http_method_names = ["get", "post", "head", "options"]

    def get_queryset(self):
        allocation_id = self.request.query_params.get("allocation")
        status_filter = self.request.query_params.get("status", "")
        return get_visible_milestones_for_user(
            self.request.user,
            allocation_id=allocation_id,
            status_filter=status_filter,
        )

    def create(self, request, *args, **kwargs):
        serializer = MilestoneCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        specs = None
        if data.get("deliverable_title"):
            specs = [
                {
                    "title": data["deliverable_title"],
                    "deliverable_type": data["deliverable_type"],
                }
            ]
        try:
            milestone = create_milestone(
                allocation_id=data["allocation_id"],
                title=data["title"],
                description=data.get("description", ""),
                due_date=data["due_date"],
                actor=request.user,
                deliverable_specs=specs,
                ip_address=get_client_ip(request),
            )
        except (DjangoPermissionDenied, DjangoValidationError) as exc:
            _raise_drf_error(exc)
        return Response(MilestoneSerializer(milestone).data, status=status.HTTP_201_CREATED)

    @action(detail=False, methods=["post"], url_path="apply-template")
    def apply_template(self, request):
        serializer = ApplyTemplateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        try:
            created = apply_template_to_allocation(
                allocation_id=data["allocation_id"],
                template_id=data["template_id"],
                start_date=data["start_date"],
                actor=request.user,
                ip_address=get_client_ip(request),
            )
        except (DjangoPermissionDenied, DjangoValidationError) as exc:
            _raise_drf_error(exc)
        return Response(
            MilestoneSerializer(created, many=True).data, status=status.HTTP_201_CREATED
        )

    @action(detail=True, methods=["post"])
    def approve(self, request, pk=None):
        milestone = self.get_object()
        try:
            approved = approve_milestone(
                milestone_id=milestone.id,
                actor=request.user,
                ip_address=get_client_ip(request),
            )
        except (DjangoPermissionDenied, DjangoValidationError) as exc:
            _raise_drf_error(exc)
        return Response(MilestoneSerializer(approved).data)


class DeliverableViewSet(viewsets.ReadOnlyModelViewSet):
    queryset = Deliverable.objects.none()
    serializer_class = DeliverableSerializer
    permission_classes = [IsAuthenticated, CanAccessDeliverable, IsSameInstitution]
    parser_classes = [MultiPartParser, FormParser, JSONParser]

    def get_queryset(self):
        return get_visible_deliverables_for_user(self.request.user)

    @action(detail=True, methods=["post"])
    def submit(self, request, pk=None):
        deliverable = self.get_object()
        serializer = DeliverableUploadSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            version = submit_deliverable_version(
                deliverable_id=deliverable.id,
                user=request.user,
                uploaded_file=serializer.validated_data["file"],
                ip_address=get_client_ip(request),
            )
        except (DjangoPermissionDenied, DjangoValidationError) as exc:
            _raise_drf_error(exc)
        return Response(DeliverableVersionSerializer(version).data, status=status.HTTP_201_CREATED)

    @extend_schema(
        parameters=[OpenApiParameter("version_id", OpenApiTypes.UUID, OpenApiParameter.PATH)],
        responses=OpenApiTypes.BINARY,
    )
    @action(
        detail=False,
        methods=["get"],
        url_path=r"versions/(?P<version_id>[^/.]+)/download",
    )
    def download_version(self, request, version_id=None):
        version_obj = (
            DeliverableVersion.objects.for_institution(request.user.institution_id)
            .select_related("deliverable", "deliverable__milestone")
            .filter(id=version_id)
            .first()
        )
        if version_obj is None:
            raise ValidationError({"detail": ["Deliverable version not found."]})
        if not can_user_view_allocation_artifacts(
            request.user, version_obj.deliverable.milestone.allocation_id
        ):
            raise PermissionDenied("You are not authorized to access this deliverable.")

        version, remote_url = get_authorized_download_url(
            version_id=version_obj.id,
            user=request.user,
            ip_address=get_client_ip(request),
        )
        if remote_url:
            return Response({"download_url": remote_url})
        return build_protected_file_response(version.file, version.original_filename)
