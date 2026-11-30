"""DRF ViewSet for Team Formation and Invitations."""

from django.core.exceptions import PermissionDenied as DjangoPermissionDenied
from django.core.exceptions import ValidationError as DjangoValidationError
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework import status, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from apps.accounts.services import get_user_in_institution
from apps.common.permissions import IsSameInstitution
from apps.common.services import get_client_ip
from apps.teams.models import TeamInvitation
from apps.teams.permissions import TEAM_COORDINATOR_ROLES, CanManageTeam
from apps.teams.selectors import get_visible_teams_for_user
from apps.teams.serializers import (
    InvitationRespondSerializer,
    RemoveMemberSerializer,
    TeamInvitationSerializer,
    TeamInviteRequestSerializer,
    TeamSerializer,
)
from apps.teams.services import (
    create_team,
    invite_student,
    lock_team,
    remove_member,
    respond_invitation,
)


def _raise_drf_error(exc: Exception) -> None:
    if isinstance(exc, DjangoPermissionDenied):
        raise PermissionDenied(str(exc)) from exc
    if isinstance(exc, DjangoValidationError):
        detail = exc.messages if hasattr(exc, "messages") else [str(exc)]
        raise ValidationError({"detail": detail}) from exc
    raise exc


class TeamViewSet(viewsets.ModelViewSet):
    serializer_class = TeamSerializer
    permission_classes = [IsAuthenticated, CanManageTeam, IsSameInstitution]
    http_method_names = ["get", "post", "head", "options"]

    def get_queryset(self):
        return get_visible_teams_for_user(self.request.user)

    def create(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            team = create_team(
                institution=request.user.institution,
                leader=request.user,
                name=serializer.validated_data["name"],
                academic_year=serializer.validated_data["academic_year"],
                ip_address=get_client_ip(request),
            )
        except (DjangoPermissionDenied, DjangoValidationError) as exc:
            _raise_drf_error(exc)
        return Response(TeamSerializer(team).data, status=status.HTTP_201_CREATED)

    @action(detail=True, methods=["post"])
    def invite(self, request, pk=None):
        team = self.get_object()
        serializer = TeamInviteRequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        invitee = get_user_in_institution(
            user_id=serializer.validated_data["invitee_id"],
            institution_id=request.user.institution_id,
        )
        if invitee is None:
            raise ValidationError({"invitee_id": ["Student not found in your institution."]})
        try:
            invitation = invite_student(
                team=team,
                invited_by=request.user,
                invitee=invitee,
                ip_address=get_client_ip(request),
            )
        except (DjangoPermissionDenied, DjangoValidationError) as exc:
            _raise_drf_error(exc)
        return Response(TeamInvitationSerializer(invitation).data, status=status.HTTP_201_CREATED)

    @extend_schema(
        parameters=[
            OpenApiParameter("invitation_id", OpenApiTypes.UUID, OpenApiParameter.PATH),
        ],
        request=InvitationRespondSerializer,
        responses=TeamInvitationSerializer,
    )
    @action(
        detail=False,
        methods=["post"],
        url_path=r"invitations/(?P<invitation_id>[^/.]+)/respond",
    )
    def respond_invite(self, request, invitation_id=None):
        serializer = InvitationRespondSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            invitation = respond_invitation(
                invitation_id=invitation_id,
                student=request.user,
                accept=(serializer.validated_data["action"] == "accept"),
                ip_address=get_client_ip(request),
            )
        except TeamInvitation.DoesNotExist as exc:
            raise ValidationError({"detail": ["Invitation not found."]}) from exc
        except (DjangoPermissionDenied, DjangoValidationError) as exc:
            _raise_drf_error(exc)
        return Response(TeamInvitationSerializer(invitation).data)

    @action(detail=True, methods=["post"])
    def remove_member(self, request, pk=None):
        team = self.get_object()
        serializer = RemoveMemberSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        target = get_user_in_institution(
            user_id=serializer.validated_data["student_id"],
            institution_id=request.user.institution_id,
        )
        if target is None:
            raise ValidationError({"student_id": ["Student not found in your institution."]})
        try:
            updated = remove_member(
                team=team,
                actor=request.user,
                target_student=target,
                ip_address=get_client_ip(request),
            )
        except (DjangoPermissionDenied, DjangoValidationError) as exc:
            _raise_drf_error(exc)
        return Response(TeamSerializer(updated).data)

    @action(detail=True, methods=["post"])
    def lock(self, request, pk=None):
        from apps.common.permissions import user_has_any_role

        if not user_has_any_role(request.user, TEAM_COORDINATOR_ROLES):
            raise PermissionDenied("Only coordinators or admins can lock teams.")
        team = self.get_object()
        try:
            locked = lock_team(
                team=team,
                actor=request.user,
                ip_address=get_client_ip(request),
            )
        except (DjangoPermissionDenied, DjangoValidationError) as exc:
            _raise_drf_error(exc)
        return Response(TeamSerializer(locked).data)
