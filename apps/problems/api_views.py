"""DRF ViewSet for Problem Statement Marketplace and workflow transitions."""

from django.core.exceptions import PermissionDenied as DjangoPermissionDenied
from django.core.exceptions import ValidationError as DjangoValidationError
from rest_framework import status, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from apps.common.permissions import IsSameInstitution
from apps.common.services import get_client_ip
from apps.problems.permissions import CanCurateProblem, CanUseMarketplace
from apps.problems.selectors import get_visible_problems_for_user, search_published_problems
from apps.problems.serializers import ProblemStatementSerializer
from apps.problems.services import (
    approve_problem,
    create_problem,
    publish_problem,
    reject_problem,
    submit_problem,
    update_problem,
)


class ProblemStatementViewSet(viewsets.ModelViewSet):
    serializer_class = ProblemStatementSerializer
    permission_classes = [IsAuthenticated, CanUseMarketplace, IsSameInstitution]

    def get_queryset(self):
        if self.action == "list":
            q = self.request.query_params.get("q", "")
            dept = self.request.query_params.get("department", "")
            skill = self.request.query_params.get("skill", "")
            year = self.request.query_params.get("academic_year", "")
            sponsored_raw = self.request.query_params.get("is_sponsored")
            is_sponsored = None
            if sponsored_raw == "true":
                is_sponsored = True
            elif sponsored_raw == "false":
                is_sponsored = False

            if any([q, dept, skill, year, is_sponsored is not None]):
                return search_published_problems(
                    institution=self.request.user.institution,
                    q=q,
                    department=dept,
                    skill=skill,
                    is_sponsored=is_sponsored,
                    academic_year=year,
                )
        return get_visible_problems_for_user(self.request.user)

    def perform_create(self, serializer):
        try:
            problem = create_problem(
                institution=self.request.user.institution,
                submitted_by=self.request.user,
                data=serializer.validated_data,
                ip_address=get_client_ip(self.request),
            )
        except DjangoValidationError as exc:
            raise ValidationError(exc.messages) from exc
        except DjangoPermissionDenied as exc:
            raise PermissionDenied(str(exc)) from exc
        serializer.instance = problem

    def perform_update(self, serializer):
        try:
            updated = update_problem(
                problem_id=self.get_object().id,
                actor=self.request.user,
                data=serializer.validated_data,
                ip_address=get_client_ip(self.request),
            )
        except DjangoValidationError as exc:
            raise ValidationError(exc.messages) from exc
        except DjangoPermissionDenied as exc:
            raise PermissionDenied(str(exc)) from exc
        serializer.instance = updated

    @action(detail=True, methods=["post"])
    def submit(self, request, pk=None):
        problem = self.get_object()
        try:
            updated = submit_problem(
                problem_id=problem.id,
                actor=request.user,
                ip_address=get_client_ip(request),
            )
        except DjangoValidationError as exc:
            raise ValidationError(exc.messages) from exc
        return Response(self.get_serializer(updated).data, status=status.HTTP_200_OK)

    @action(
        detail=True,
        methods=["post"],
        permission_classes=[IsAuthenticated, CanCurateProblem, IsSameInstitution],
    )
    def approve(self, request, pk=None):
        problem = self.get_object()
        try:
            updated = approve_problem(
                problem_id=problem.id,
                actor=request.user,
                notes=request.data.get("notes", ""),
                ip_address=get_client_ip(request),
            )
        except DjangoValidationError as exc:
            raise ValidationError(exc.messages) from exc
        return Response(self.get_serializer(updated).data, status=status.HTTP_200_OK)

    @action(
        detail=True,
        methods=["post"],
        permission_classes=[IsAuthenticated, CanCurateProblem, IsSameInstitution],
    )
    def reject(self, request, pk=None):
        problem = self.get_object()
        try:
            updated = reject_problem(
                problem_id=problem.id,
                actor=request.user,
                notes=request.data.get("notes", ""),
                ip_address=get_client_ip(request),
            )
        except DjangoValidationError as exc:
            raise ValidationError(exc.messages) from exc
        return Response(self.get_serializer(updated).data, status=status.HTTP_200_OK)

    @action(
        detail=True,
        methods=["post"],
        permission_classes=[IsAuthenticated, CanCurateProblem, IsSameInstitution],
    )
    def publish(self, request, pk=None):
        problem = self.get_object()
        try:
            updated = publish_problem(
                problem_id=problem.id,
                actor=request.user,
                ip_address=get_client_ip(request),
            )
        except DjangoValidationError as exc:
            raise ValidationError(exc.messages) from exc
        return Response(self.get_serializer(updated).data, status=status.HTTP_200_OK)
