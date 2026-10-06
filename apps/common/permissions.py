"""Reusable role-based and tenant-scoped permission mixins and DRF classes."""

from collections.abc import Iterable

from django.contrib.auth.mixins import LoginRequiredMixin
from django.core.exceptions import PermissionDenied
from rest_framework.permissions import BasePermission


def user_has_any_role(user, roles: Iterable[str]) -> bool:
    """Returns True if user is authenticated and belongs to any required role."""
    if not user or not user.is_authenticated:
        return False
    if user.is_superuser:
        return True
    return user.groups.filter(name__in=list(roles)).exists()


class RoleRequiredMixin(LoginRequiredMixin):
    """Django CBV mixin restricting access to specific canonical roles."""

    required_roles: tuple[str, ...] = ()

    def dispatch(self, request, *args, **kwargs):
        if not request.user.is_authenticated:
            return self.handle_no_permission()
        if self.required_roles and not user_has_any_role(request.user, self.required_roles):
            raise PermissionDenied("You do not have permission to access this resource.")
        return super().dispatch(request, *args, **kwargs)


class InstitutionQuerysetMixin:
    """CBV mixin enforcing queryset scoping to request.institution."""

    def get_queryset(self):
        qs = super().get_queryset()
        institution = getattr(self.request, "institution", None) or getattr(
            self.request.user, "institution", None
        )
        if institution is None:
            return qs.none()
        return qs.filter(institution=institution)


class HasRolePermission(BasePermission):
    """DRF permission checking view.required_roles."""

    def has_permission(self, request, view) -> bool:
        roles = getattr(view, "required_roles", ())
        if not request.user or not request.user.is_authenticated:
            return False
        if not roles:
            return True
        return user_has_any_role(request.user, roles)


class IsSameInstitution(BasePermission):
    """DRF object-level permission verifying object belongs to user's institution."""

    def has_object_permission(self, request, view, obj) -> bool:
        user_inst_id = getattr(request.user, "institution_id", None)
        obj_inst_id = getattr(obj, "institution_id", None)
        return user_inst_id is not None and user_inst_id == obj_inst_id
