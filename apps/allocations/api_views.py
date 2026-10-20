"""DRF ViewSet for Allocations, Preferences, and Allocation Runs."""

from dataclasses import asdict

from django.core.exceptions import PermissionDenied as DjangoPermissionDenied
from django.core.exceptions import ValidationError as DjangoValidationError
from rest_framework import status, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from apps.allocations.permissions import CanRunAllocation, CanViewOrManageAllocation
from apps.allocations.selectors import get_allocations_for_user
from apps.allocations.serializers import (
    AdjustAllocationRequestSerializer,
    PreferenceSubmitSerializer,
    ProjectAllocationSerializer,
    RunAllocationRequestSerializer,
    TeamPreferenceSerializer,
)
from apps.allocations.services import adjust_allocation, run_allocation, submit_preferences
from apps.common.permissions import IsSameInstitution
from apps.common.services import get_client_ip


def _raise_drf_error(exc: Exception) -> None:
    if isinstance(exc, DjangoPermissionDenied):
        raise PermissionDenied(str(exc)) from exc
    if isinstance(exc, DjangoValidationError):
        detail = exc.messages if hasattr(exc, "messages") else [str(exc)]
        raise ValidationError({"detail": detail}) from exc
    raise exc


class ProjectAllocationViewSet(viewsets.ReadOnlyModelViewSet):
    serializer_class = ProjectAllocationSerializer
    permission_classes = [IsAuthenticated, CanViewOrManageAllocation, IsSameInstitution]

    def get_queryset(self):
        year = self.request.query_params.get("academic_year", "")
        return get_allocations_for_user(self.request.user, academic_year=year)

    @action(detail=False, methods=["post"])
    def preferences(self, request):
        serializer = PreferenceSubmitSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            prefs = submit_preferences(
                team_id=serializer.validated_data["team_id"],
                actor=request.user,
                problem_ids_in_order=serializer.validated_data["problem_ids"],
                ip_address=get_client_ip(request),
            )
        except (DjangoPermissionDenied, DjangoValidationError) as exc:
            _raise_drf_error(exc)
        return Response(TeamPreferenceSerializer(prefs, many=True).data, status=status.HTTP_200_OK)

    @action(detail=False, methods=["post"], permission_classes=[IsAuthenticated, CanRunAllocation])
    def run(self, request):
        serializer = RunAllocationRequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            report = run_allocation(
                institution=request.user.institution,
                actor=request.user,
                academic_year=serializer.validated_data["academic_year"],
                dry_run=serializer.validated_data["dry_run"],
                allow_unranked_fallback=serializer.validated_data["allow_unranked_fallback"],
                ip_address=get_client_ip(request),
            )
        except (DjangoPermissionDenied, DjangoValidationError) as exc:
            _raise_drf_error(exc)
        return Response(asdict(report), status=status.HTTP_200_OK)

    @action(detail=True, methods=["post"], permission_classes=[IsAuthenticated, CanRunAllocation])
    def adjust(self, request, pk=None):
        allocation = self.get_object()
        serializer = AdjustAllocationRequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            updated = adjust_allocation(
                allocation_id=allocation.id,
                actor=request.user,
                new_problem_id=serializer.validated_data.get("new_problem_id"),
                new_supervisor_id=serializer.validated_data.get("new_supervisor_id"),
                notes=serializer.validated_data.get("notes", ""),
                ip_address=get_client_ip(request),
            )
        except (DjangoPermissionDenied, DjangoValidationError) as exc:
            _raise_drf_error(exc)
        return Response(ProjectAllocationSerializer(updated).data)
