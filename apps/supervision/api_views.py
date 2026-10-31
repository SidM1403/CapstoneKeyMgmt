"""DRF ViewSets for Supervision Meeting Logs and Async Repository Links."""

from django.core.exceptions import PermissionDenied as DjangoPermissionDenied
from django.core.exceptions import ValidationError as DjangoValidationError
from rest_framework import status, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from apps.common.permissions import IsSameInstitution
from apps.common.services import get_client_ip
from apps.supervision.permissions import CanAccessSupervisionResource
from apps.supervision.selectors import (
    get_visible_meetings_for_user,
    get_visible_repo_links_for_user,
)
from apps.supervision.serializers import (
    MeetingLogSerializer,
    MeetingNotesRequestSerializer,
    MeetingScheduleRequestSerializer,
    ProjectRepositoryLinkSerializer,
    RepositoryLinkRequestSerializer,
    SupervisorFeedbackRequestSerializer,
)
from apps.supervision.services import (
    link_repository,
    record_meeting_notes,
    schedule_meeting,
    submit_supervisor_feedback,
)


def _raise_drf_error(exc: Exception) -> None:
    if isinstance(exc, DjangoPermissionDenied):
        raise PermissionDenied(str(exc)) from exc
    if isinstance(exc, DjangoValidationError):
        detail = exc.messages if hasattr(exc, "messages") else [str(exc)]
        raise ValidationError({"detail": detail}) from exc
    raise exc


class MeetingLogViewSet(viewsets.ModelViewSet):
    serializer_class = MeetingLogSerializer
    permission_classes = [IsAuthenticated, CanAccessSupervisionResource, IsSameInstitution]
    http_method_names = ["get", "post", "head", "options"]

    def get_queryset(self):
        return get_visible_meetings_for_user(
            self.request.user,
            allocation_id=self.request.query_params.get("allocation"),
        )

    def create(self, request, *args, **kwargs):
        serializer = MeetingScheduleRequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        try:
            meeting = schedule_meeting(
                allocation_id=data["allocation_id"],
                actor=request.user,
                scheduled_at=data["scheduled_at"],
                agenda=data["agenda"],
                attendee_ids=data.get("attendee_ids"),
                ip_address=get_client_ip(request),
            )
        except (DjangoPermissionDenied, DjangoValidationError) as exc:
            _raise_drf_error(exc)
        return Response(MeetingLogSerializer(meeting).data, status=status.HTTP_201_CREATED)

    @action(detail=True, methods=["post"])
    def notes(self, request, pk=None):
        meeting = self.get_object()
        serializer = MeetingNotesRequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        try:
            updated = record_meeting_notes(
                meeting_id=meeting.id,
                actor=request.user,
                notes=data["notes"],
                action_items=data.get("action_items"),
                actual_date=data.get("actual_date"),
                status=data["status"],
                ip_address=get_client_ip(request),
            )
        except (DjangoPermissionDenied, DjangoValidationError) as exc:
            _raise_drf_error(exc)
        return Response(MeetingLogSerializer(updated).data)

    @action(detail=True, methods=["post"])
    def feedback(self, request, pk=None):
        meeting = self.get_object()
        serializer = SupervisorFeedbackRequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            updated = submit_supervisor_feedback(
                meeting_id=meeting.id,
                supervisor=request.user,
                feedback=serializer.validated_data["feedback"],
                ip_address=get_client_ip(request),
            )
        except (DjangoPermissionDenied, DjangoValidationError) as exc:
            _raise_drf_error(exc)
        return Response(MeetingLogSerializer(updated).data)


class RepositoryLinkViewSet(viewsets.ModelViewSet):
    serializer_class = ProjectRepositoryLinkSerializer
    permission_classes = [IsAuthenticated, CanAccessSupervisionResource, IsSameInstitution]
    http_method_names = ["get", "post", "head", "options"]

    def get_queryset(self):
        return get_visible_repo_links_for_user(self.request.user)

    def create(self, request, *args, **kwargs):
        serializer = RepositoryLinkRequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        try:
            link = link_repository(
                allocation_id=data["allocation_id"],
                actor=request.user,
                provider=data["provider"],
                repo_url=data["repo_url"],
                access_token=data.get("access_token", ""),
                ip_address=get_client_ip(request),
            )
        except (DjangoPermissionDenied, DjangoValidationError) as exc:
            _raise_drf_error(exc)
        return Response(ProjectRepositoryLinkSerializer(link).data, status=status.HTTP_201_CREATED)
