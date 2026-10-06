"""Tenant resolution and MFA enforcement middlewares."""

from django.conf import settings
from django.contrib.auth import logout
from django.http import HttpResponseForbidden
from django.shortcuts import redirect
from django.urls import reverse

from apps.common.models import Institution

MFA_EXEMPT_PREFIXES = (
    "/accounts/mfa/",
    "/accounts/logout/",
    "/accounts/login/",
    "/health/",
    "/ready/",
    "/static/",
    "/i18n/",
)


class InstitutionMiddleware:
    """Attaches request.institution safely and blocks inactive tenants."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        request.institution = None
        if request.path.startswith(("/health/", "/ready/")):
            return self.get_response(request)

        user = getattr(request, "user", None)

        if user is not None and user.is_authenticated:
            institution = getattr(user, "institution", None)
            if institution is not None:
                if not institution.is_active:
                    logout(request)
                    return HttpResponseForbidden("Your institution account is currently inactive.")
                request.institution = institution
            elif not user.is_superuser:
                return HttpResponseForbidden(
                    "User account is not assigned to an active institution."
                )
        else:
            host = request.get_host().split(":")[0].lower()
            matched = Institution.objects.filter(domain__iexact=host).first()
            if matched is not None:
                if not matched.is_active:
                    return HttpResponseForbidden("This institution portal is currently inactive.")
                request.institution = matched
            else:
                request.institution = (
                    Institution.objects.filter(is_active=True).order_by("created_at").first()
                )

        return self.get_response(request)


class AdminCoordinatorMFAMiddleware:
    """Enforces TOTP MFA for Administrator and Project Coordinator roles."""

    ENFORCED_ROLES = ("Administrator", "Project Coordinator")

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        if not getattr(settings, "MFA_ENFORCE_ADMIN", True):
            return self.get_response(request)

        user = getattr(request, "user", None)
        if user is not None and user.is_authenticated:
            path = request.path
            if any(path.startswith(prefix) for prefix in MFA_EXEMPT_PREFIXES):
                return self.get_response(request)

            requires_mfa = any(
                hasattr(user, "has_role") and user.has_role(role) for role in self.ENFORCED_ROLES
            )
            if requires_mfa and not (hasattr(user, "is_verified") and user.is_verified()):
                has_device = user.totpdevice_set.filter(confirmed=True).exists()
                target = "accounts:mfa_verify" if has_device else "accounts:mfa_setup"
                return redirect(reverse(target))

        return self.get_response(request)
