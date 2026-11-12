"""DRF API endpoints for Rubrics, Vivas, Evaluations, and Moderation under the Grading Firewall."""

from django.core.exceptions import PermissionDenied as DjangoPermissionDenied
from django.core.exceptions import ValidationError as DjangoValidationError
from django.http import HttpResponse
from drf_spectacular.utils import extend_schema
from rest_framework import status, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.accounts.roles import ROLE_STUDENT, ROLE_SUPERVISOR
from apps.common.permissions import IsSameInstitution, user_has_any_role
from apps.common.services import get_client_ip
from apps.evaluations.permissions import (
    COORDINATOR_ADMIN_ROLES,
    EVALUATION_STAFF_ROLES,
    MODERATION_STAFF_ROLES,
    CanManageRubricsAndModeration,
    CanSubmitEvaluation,
    DenySponsors,
)
from apps.evaluations.selectors import (
    get_visible_evaluations_for_user,
    get_visible_moderations_for_user,
    get_visible_rubrics_for_user,
    get_visible_vivas_for_user,
)
from apps.evaluations.serializers import (
    EvaluationSerializer,
    EvaluationSubmitInputSerializer,
    ModerationResolveInputSerializer,
    ModerationSerializer,
    RubricSerializer,
    VivaScheduleSerializer,
)
from apps.evaluations.services import (
    create_rubric,
    generate_viva_ics,
    get_aggregated_evaluation_summary,
    resolve_moderation,
    schedule_viva,
    submit_evaluation,
)


def _translate_domain_error(exc: Exception) -> None:
    if isinstance(exc, DjangoPermissionDenied):
        raise PermissionDenied(str(exc)) from exc
    if isinstance(exc, DjangoValidationError):
        detail = exc.messages if hasattr(exc, "messages") else [str(exc)]
        raise ValidationError({"detail": detail}) from exc
    raise exc


class RubricViewSet(viewsets.ModelViewSet):
    serializer_class = RubricSerializer
    permission_classes = [
        IsAuthenticated,
        DenySponsors,
        CanManageRubricsAndModeration,
        IsSameInstitution,
    ]
    http_method_names = ["get", "post", "head", "options"]

    def get_queryset(self):
        return get_visible_rubrics_for_user(self.request.user)

    def create(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            rubric = create_rubric(
                actor=request.user,
                name=serializer.validated_data["name"],
                programme=serializer.validated_data["programme"],
                criteria=serializer.validated_data["criteria"],
                divergence_threshold_pct=serializer.validated_data.get(
                    "divergence_threshold_pct", "15.00"
                ),
                is_active=serializer.validated_data.get("is_active", True),
                ip_address=get_client_ip(request),
            )
        except (DjangoPermissionDenied, DjangoValidationError) as exc:
            _translate_domain_error(exc)
        return Response(self.get_serializer(rubric).data, status=status.HTTP_201_CREATED)


class VivaScheduleViewSet(viewsets.ModelViewSet):
    serializer_class = VivaScheduleSerializer
    permission_classes = [IsAuthenticated, DenySponsors, IsSameInstitution]
    http_method_names = ["get", "post", "head", "options"]

    def get_queryset(self):
        return get_visible_vivas_for_user(self.request.user)

    def initial(self, request, *args, **kwargs):
        super().initial(request, *args, **kwargs)
        if request.method not in ("GET", "HEAD", "OPTIONS") and not user_has_any_role(
            request.user, COORDINATOR_ADMIN_ROLES
        ):
            raise PermissionDenied("Only coordinators or administrators may schedule vivas.")

    def create(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            viva = schedule_viva(
                actor=request.user,
                allocation_id=serializer.validated_data["allocation"].id,
                scheduled_at=serializer.validated_data["scheduled_at"],
                venue=serializer.validated_data["venue"],
                examiner_ids=serializer.validated_data["examiner_ids"],
                notes=serializer.validated_data.get("notes", ""),
                ip_address=get_client_ip(request),
            )
        except (DjangoPermissionDenied, DjangoValidationError) as exc:
            _translate_domain_error(exc)
        return Response(self.get_serializer(viva).data, status=status.HTTP_201_CREATED)

    @action(detail=True, methods=["get"])
    def ics(self, request, pk=None):
        viva = self.get_object()
        try:
            filename, payload = generate_viva_ics(viva_id=viva.id, user=request.user)
        except (DjangoPermissionDenied, DjangoValidationError) as exc:
            _translate_domain_error(exc)
        resp = HttpResponse(payload, content_type="text/calendar; charset=utf-8")
        resp["Content-Disposition"] = f'attachment; filename="{filename}"'
        return resp


class EvaluationViewSet(viewsets.ModelViewSet):
    serializer_class = EvaluationSerializer
    permission_classes = [IsAuthenticated, DenySponsors, CanSubmitEvaluation, IsSameInstitution]
    http_method_names = ["get", "post", "head", "options"]

    def get_queryset(self):
        return get_visible_evaluations_for_user(self.request.user)

    def create(self, request, *args, **kwargs):
        serializer = EvaluationSubmitInputSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            evaluation = submit_evaluation(
                allocation_id=serializer.validated_data["allocation_id"],
                examiner=request.user,
                rubric_id=serializer.validated_data["rubric_id"],
                scores_dict=serializer.validated_data["scores"],
                comments=serializer.validated_data.get("comments", ""),
                is_final=serializer.validated_data.get("is_final", True),
                ip_address=get_client_ip(request),
            )
        except (DjangoPermissionDenied, DjangoValidationError) as exc:
            _translate_domain_error(exc)
        return Response(EvaluationSerializer(evaluation).data, status=status.HTTP_201_CREATED)


class ModerationViewSet(viewsets.ReadOnlyModelViewSet):
    serializer_class = ModerationSerializer
    permission_classes = [IsAuthenticated, DenySponsors, IsSameInstitution]

    def get_queryset(self):
        return get_visible_moderations_for_user(
            self.request.user,
            status_filter=self.request.query_params.get("status", ""),
        )

    def initial(self, request, *args, **kwargs):
        super().initial(request, *args, **kwargs)
        if not user_has_any_role(request.user, MODERATION_STAFF_ROLES):
            raise PermissionDenied("Moderation queue is restricted to coordination staff.")

    @action(detail=True, methods=["post"])
    def resolve(self, request, pk=None):
        moderation = self.get_object()
        serializer = ModerationResolveInputSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            updated = resolve_moderation(
                moderation_id=moderation.id,
                moderator=request.user,
                moderated_score=serializer.validated_data["moderated_score"],
                resolution=serializer.validated_data["resolution"],
                ip_address=get_client_ip(request),
            )
        except (DjangoPermissionDenied, DjangoValidationError) as exc:
            _translate_domain_error(exc)
        return Response(ModerationSerializer(updated).data)


class EvaluationSummaryAPIView(APIView):
    """Aggregated evaluation summary strictly shielded from External Sponsors."""

    permission_classes = [IsAuthenticated, DenySponsors]

    @extend_schema(responses={200: dict})
    def get(self, request, allocation_id):
        if not user_has_any_role(
            request.user, (*EVALUATION_STAFF_ROLES, ROLE_SUPERVISOR, ROLE_STUDENT)
        ):
            raise PermissionDenied("Insufficient permissions to view evaluation summary.")
        try:
            data = get_aggregated_evaluation_summary(
                allocation_id=allocation_id,
                institution_id=request.user.institution_id,
                user=request.user,
            )
        except (DjangoPermissionDenied, DjangoValidationError) as exc:
            _translate_domain_error(exc)
        return Response(data)
