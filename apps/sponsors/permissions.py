"""Authorization permissions for sponsor portal and coordinator management."""

from rest_framework.permissions import BasePermission

from apps.accounts.roles import ROLE_ADMIN, ROLE_COORDINATOR, ROLE_HOD, ROLE_SPONSOR
from apps.common.permissions import user_has_any_role

SPONSOR_MANAGER_ROLES = (ROLE_COORDINATOR, ROLE_ADMIN)
SPONSOR_VIEW_ROLES = (ROLE_SPONSOR, ROLE_COORDINATOR, ROLE_ADMIN, ROLE_HOD)


class CanAccessSponsorModule(BasePermission):
    """DRF permission allowing only sponsors (for self) and managers/HoD."""

    def has_permission(self, request, view) -> bool:
        return user_has_any_role(request.user, SPONSOR_VIEW_ROLES)

    def has_object_permission(self, request, view, obj) -> bool:
        if request.user.institution_id != getattr(obj, "institution_id", None):
            return False
        if user_has_any_role(request.user, (ROLE_COORDINATOR, ROLE_ADMIN, ROLE_HOD)):
            return True
        if user_has_any_role(request.user, (ROLE_SPONSOR,)):
            contact_id = getattr(obj, "contact_person_id", None)
            if contact_id is None and hasattr(obj, "sponsor"):
                contact_id = obj.sponsor.contact_person_id
            elif contact_id is None and hasattr(obj, "agreement"):
                contact_id = obj.agreement.sponsor.contact_person_id
            return contact_id == request.user.id
        return False


class CanManageSponsors(BasePermission):
    """DRF permission restricting verification and payment marking to Coordinators/Admins."""

    def has_permission(self, request, view) -> bool:
        return user_has_any_role(request.user, SPONSOR_MANAGER_ROLES)
