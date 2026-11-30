"""Thin views for authentication, role-aware dashboard, MFA, and DPDP privacy."""

from django.contrib import messages
from django.contrib.auth import logout
from django.contrib.auth.mixins import LoginRequiredMixin
from django.contrib.auth.views import LoginView as DjangoLoginView
from django.http import HttpResponse, JsonResponse
from django.shortcuts import redirect, render
from django.utils.decorators import method_decorator
from django.utils.translation import gettext_lazy as _
from django.views import View
from django.views.generic import TemplateView
from django_otp import login as otp_login
from django_otp.plugins.otp_totp.models import TOTPDevice
from django_ratelimit.decorators import ratelimit

from apps.accounts.forms import ConsentUpdateForm, LoginForm, ProfileUpdateForm, TOTPTokenForm
from apps.accounts.services import (
    export_user_personal_data,
    get_or_create_unconfirmed_totp_device,
    record_consent,
    request_account_anonymization,
    update_user_profile,
)
from apps.common.models import ConsentRecord
from apps.common.permissions import RoleRequiredMixin
from apps.common.services import get_client_ip


def _login_ratelimit_ip(group, request) -> str:
    """Resolve client IP safely behind reverse proxies where REMOTE_ADDR may be empty."""
    return get_client_ip(request) or "127.0.0.1"


@method_decorator(
    ratelimit(key=_login_ratelimit_ip, rate="10/m", method="POST", block=False), name="post"
)
@method_decorator(
    ratelimit(key="post:username", rate="5/m", method="POST", block=False), name="post"
)
class RateLimitedLoginView(DjangoLoginView):
    """Login view protected by IP and username rate limiting."""

    template_name = "accounts/login.html"
    authentication_form = LoginForm
    redirect_authenticated_user = True

    def post(self, request, *args, **kwargs):
        if getattr(request, "limited", False):
            return HttpResponse(
                _("Too many login attempts. Please wait a minute and try again."),
                status=429,
            )
        return super().post(request, *args, **kwargs)


class LogoutView(View):
    """Logs the user out via POST."""

    def post(self, request):
        logout(request)
        messages.info(request, _("You have been signed out."))
        return redirect("home")


class RoleDashboardView(LoginRequiredMixin, TemplateView):
    """Role-aware workspace landing page."""

    template_name = "accounts/dashboard.html"

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        user = self.request.user
        ctx["roles"] = user.role_names
        ctx["institution"] = getattr(self.request, "institution", None)
        ctx["notifications"] = user.notifications.filter(is_read=False)[:5]

        # Contextual summary for dashboard widgets
        active_team = None
        active_allocation = None
        if hasattr(user, "team_memberships"):
            membership = user.team_memberships.select_related("team").first()
            if membership:
                active_team = membership.team
                try:
                    active_allocation = getattr(active_team, "allocation", None)
                except Exception:
                    active_allocation = None

        ctx["active_team"] = active_team
        ctx["active_allocation"] = active_allocation

        if active_allocation:
            ctx["milestones_list"] = list(active_allocation.milestones.order_by("due_date")[:4])
            ctx["milestones_approved"] = active_allocation.milestones.filter(
                status="approved"
            ).count()
            ctx["milestones_total"] = active_allocation.milestones.count()

        return ctx


class CoordinatorOnlyCheckView(RoleRequiredMixin, TemplateView):
    """Protected coordinator-only view used for RBAC verification and management."""

    required_roles = ("Project Coordinator", "Administrator")
    template_name = "accounts/coordinator_panel.html"


class ProfileView(LoginRequiredMixin, View):
    """Allows authenticated users to inspect and update non-privileged profile fields."""

    template_name = "accounts/profile.html"

    def get(self, request):
        form = ProfileUpdateForm(
            initial={
                "first_name": request.user.first_name,
                "last_name": request.user.last_name,
                "phone": request.user.phone,
                "department": request.user.department,
                "expertise_areas": ", ".join(request.user.expertise_areas),
            }
        )
        return render(request, self.template_name, {"form": form})

    def post(self, request):
        form = ProfileUpdateForm(request.POST)
        if form.is_valid():
            update_user_profile(
                user=request.user,
                ip_address=get_client_ip(request),
                **form.cleaned_data,
            )
            messages.success(request, _("Profile updated."))
            return redirect("accounts:profile")
        return render(request, self.template_name, {"form": form}, status=400)


class MFASetupView(LoginRequiredMixin, View):
    """Displays TOTP QR setup and confirms initial 6-digit token."""

    template_name = "accounts/mfa_setup.html"

    def get(self, request):
        device, qr_uri = get_or_create_unconfirmed_totp_device(request.user)
        return render(
            request,
            self.template_name,
            {"form": TOTPTokenForm(), "qr_uri": qr_uri, "secret_key": device.key},
        )

    def post(self, request):
        form = TOTPTokenForm(request.POST)
        device, qr_uri = get_or_create_unconfirmed_totp_device(request.user)
        if form.is_valid() and device.verify_token(form.cleaned_data["token"]):
            device.confirmed = True
            device.save(update_fields=["confirmed"])
            otp_login(request, device)
            messages.success(request, _("Two-factor authentication is now enabled."))
            return redirect("accounts:dashboard")
        messages.error(request, _("Invalid verification code. Please try again."))
        return render(
            request,
            self.template_name,
            {"form": form, "qr_uri": qr_uri, "secret_key": device.key},
            status=400,
        )


class MFAVerifyView(LoginRequiredMixin, View):
    """Verifies TOTP token for users with a confirmed device."""

    template_name = "accounts/mfa_verify.html"

    def get(self, request):
        if not TOTPDevice.objects.filter(user=request.user, confirmed=True).exists():
            return redirect("accounts:mfa_setup")
        return render(request, self.template_name, {"form": TOTPTokenForm()})

    def post(self, request):
        form = TOTPTokenForm(request.POST)
        devices = TOTPDevice.objects.filter(user=request.user, confirmed=True)
        if not devices.exists():
            return redirect("accounts:mfa_setup")

        if form.is_valid():
            token = form.cleaned_data["token"]
            for device in devices:
                if device.verify_token(token):
                    otp_login(request, device)
                    return redirect("accounts:dashboard")

        messages.error(request, _("Invalid authentication code."))
        return render(request, self.template_name, {"form": form}, status=400)


class PrivacyDashboardView(LoginRequiredMixin, View):
    """DPDP Act 2023 consent management, export, and erasure request hub."""

    template_name = "accounts/privacy.html"

    def get(self, request):
        existing = {
            c.purpose: c
            for c in ConsentRecord.objects.filter(
                institution=request.user.institution, user=request.user
            )
        }
        purposes = [
            {"code": code, "label": label, "record": existing.get(code)}
            for code, label in ConsentRecord.Purpose.choices
        ]
        return render(request, self.template_name, {"purposes": purposes})

    def post(self, request):
        form = ConsentUpdateForm(request.POST)
        if form.is_valid():
            record_consent(
                user=request.user,
                purpose=form.cleaned_data["purpose"],
                granted=form.cleaned_data["granted"],
                ip_address=get_client_ip(request),
            )
            messages.success(request, _("Privacy consent preference updated."))
        return redirect("accounts:privacy")


class PrivacyDataExportView(LoginRequiredMixin, View):
    """DPDP Act 2023 personal data JSON export endpoint."""

    def get(self, request):
        payload = export_user_personal_data(
            user=request.user,
            ip_address=get_client_ip(request),
        )
        return JsonResponse(payload, json_dumps_params={"indent": 2})


class PrivacyDeleteRequestView(LoginRequiredMixin, View):
    """DPDP Act 2023 data-subject anonymization & account deactivation endpoint."""

    def post(self, request):
        user = request.user
        ip_addr = get_client_ip(request)
        logout(request)
        request_account_anonymization(user=user, ip_address=ip_addr)
        messages.info(request, _("Your account data has been anonymized per your request."))
        return redirect("home")
