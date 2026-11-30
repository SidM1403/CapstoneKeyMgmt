"""DRF APIs for Institutional Archive & Cached Public Showcase."""

from django.core.cache import cache
from django.core.exceptions import PermissionDenied as DjangoPermissionDenied
from django.core.exceptions import ValidationError as DjangoValidationError
from django.http import Http404
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework import status, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response

from apps.archive.cache import (
    SHOWCASE_CACHE_TTL_SECONDS,
    showcase_detail_cache_key,
    showcase_list_cache_key,
)
from apps.archive.models import ArchiveEntry
from apps.archive.permissions import CanManageShowcasePermission
from apps.archive.selectors import get_institutional_archive_queryset, get_public_showcase_queryset
from apps.archive.serializers import (
    ArchiveCreateInputSerializer,
    ArchiveEntrySerializer,
    PublicShowcaseItemSerializer,
    ShowcasePermissionInputSerializer,
)
from apps.archive.services import (
    archive_project,
    serialize_public_showcase_entry,
    set_showcase_permission,
)
from apps.common.permissions import IsSameInstitution
from apps.common.services import get_client_ip


def _translate_err(exc: Exception) -> None:
    if isinstance(exc, DjangoPermissionDenied):
        raise PermissionDenied(str(exc)) from exc
    if isinstance(exc, DjangoValidationError):
        detail = exc.messages if hasattr(exc, "messages") else [str(exc)]
        raise ValidationError({"detail": detail}) from exc
    raise exc


class ArchiveEntryViewSet(viewsets.ModelViewSet):
    queryset = ArchiveEntry.objects.none()
    serializer_class = ArchiveEntrySerializer
    permission_classes = [IsAuthenticated, CanManageShowcasePermission, IsSameInstitution]
    http_method_names = ["get", "post", "head", "options"]

    def get_queryset(self):
        return get_institutional_archive_queryset(
            institution_id=self.request.user.institution_id,
            query=self.request.query_params.get("q", ""),
            department=self.request.query_params.get("department", ""),
        )

    @extend_schema(request=ArchiveCreateInputSerializer, responses=ArchiveEntrySerializer)
    def create(self, request, *args, **kwargs):
        serializer = ArchiveCreateInputSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            entry = archive_project(
                allocation_id=serializer.validated_data["allocation_id"],
                actor=request.user,
                abstract=serializer.validated_data["abstract"],
                keywords=serializer.validated_data.get("keywords", []),
                repository_url=serializer.validated_data.get("repository_url", ""),
                outcomes=serializer.validated_data.get("outcomes", []),
                ip_address=get_client_ip(request),
            )
        except (DjangoPermissionDenied, DjangoValidationError) as exc:
            _translate_err(exc)
        return Response(ArchiveEntrySerializer(entry).data, status=status.HTTP_201_CREATED)

    @extend_schema(request=ShowcasePermissionInputSerializer, responses=ArchiveEntrySerializer)
    @action(detail=True, methods=["post"], url_path="set-permission")
    def set_permission(self, request, pk=None):
        entry = self.get_object()
        serializer = ShowcasePermissionInputSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            set_showcase_permission(
                archive_entry_id=entry.id,
                coordinator=request.user,
                is_public=serializer.validated_data["is_public"],
                restricted_fields=serializer.validated_data.get("restricted_fields", []),
                ip_address=get_client_ip(request),
            )
        except (DjangoPermissionDenied, DjangoValidationError) as exc:
            _translate_err(exc)
        entry.refresh_from_db()
        return Response(ArchiveEntrySerializer(entry).data)


class PublicShowcaseViewSet(viewsets.ViewSet):
    """Unauthenticated cached public showcase respecting ShowcasePermission & restricted_fields."""

    permission_classes = [AllowAny]
    authentication_classes = []

    @extend_schema(
        parameters=[
            OpenApiParameter(name="q", type=str, required=False),
            OpenApiParameter(name="department", type=str, required=False),
        ],
        responses=PublicShowcaseItemSerializer(many=True),
    )
    def list(self, request):
        query = request.query_params.get("q", "")
        department = request.query_params.get("department", "")
        key = showcase_list_cache_key(query=query, department=department)
        items = cache.get(key)
        if items is None:
            qs = get_public_showcase_queryset(query=query, department=department)
            items = [serialize_public_showcase_entry(e) for e in qs]
            cache.set(key, items, timeout=SHOWCASE_CACHE_TTL_SECONDS)
        return Response({"results": items})

    @extend_schema(
        parameters=[OpenApiParameter("id", OpenApiTypes.UUID, OpenApiParameter.PATH)],
        responses=PublicShowcaseItemSerializer,
    )
    def retrieve(self, request, pk=None):
        key = showcase_detail_cache_key(pk)
        item = cache.get(key)
        if item is None:
            entry = get_public_showcase_queryset().filter(pk=pk).first()
            if entry is None:
                raise Http404("Public showcase entry not found.")
            item = serialize_public_showcase_entry(entry)
            cache.set(key, item, timeout=SHOWCASE_CACHE_TTL_SECONDS)
        return Response(item)
