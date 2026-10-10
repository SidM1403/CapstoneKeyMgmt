"""Thin CBVs for sponsor portal, onboarding, agreements, and coordinator verification."""

from django.contrib import messages
from django.contrib.auth.mixins import LoginRequiredMixin
from django.core.exceptions import PermissionDenied, ValidationError
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.utils.translation import gettext_lazy as _
from django.views import View
from django.views.generic import ListView

from apps.accounts.roles import ROLE_ADMIN, ROLE_COORDINATOR, ROLE_HOD, ROLE_SPONSOR
from apps.common.permissions import RoleRequiredMixin
from apps.common.services import get_client_ip
from apps.common.storage import build_protected_file_response
from apps.milestones.selectors import get_visible_milestones_for_user
from apps.problems.selectors import get_visible_problems_for_user
from apps.sponsors.forms import (
    PaymentMilestoneForm,
    SponsorOnboardingForm,
    SponsorshipAgreementForm,
)
from apps.sponsors.models import Sponsor
from apps.sponsors.selectors import (
    get_visible_agreements_for_user,
    get_visible_payment_milestones_for_user,
    get_visible_sponsors_for_user,
)
from apps.sponsors.services import (
    add_payment_milestone,
    create_sponsorship_agreement,
    mark_payment_milestone_paid,
    onboard_sponsor,
    verify_sponsor,
)


class SponsorPortalView(RoleRequiredMixin, ListView):
    """Portal showing only the sponsor's own profile, agreements, and payment milestones."""

    required_roles = (ROLE_SPONSOR, ROLE_COORDINATOR, ROLE_ADMIN, ROLE_HOD)
    template_name = "sponsors/portal.html"
    context_object_name = "agreements"

    def get_queryset(self):
        return get_visible_agreements_for_user(self.request.user)

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        ctx["sponsor"] = get_visible_sponsors_for_user(self.request.user).first()
        ctx["milestones"] = get_visible_payment_milestones_for_user(self.request.user)
        ctx["project_milestones"] = (
            get_visible_milestones_for_user(self.request.user)
            if self.request.user.has_role(ROLE_SPONSOR)
            else []
        )
        return ctx


class SponsorOnboardView(LoginRequiredMixin, View):
    """Allows an external sponsor user to create or update their organization profile."""

    template_name = "sponsors/onboard.html"

    def get(self, request):
        existing = (
            Sponsor.objects.for_institution(request.institution)
            .filter(contact_person=request.user)
            .first()
        )
        form = SponsorOnboardingForm(instance=existing)
        return render(request, self.template_name, {"form": form, "sponsor": existing})

    def post(self, request):
        existing = (
            Sponsor.objects.for_institution(request.institution)
            .filter(contact_person=request.user)
            .first()
        )
        form = SponsorOnboardingForm(request.POST, instance=existing)
        if form.is_valid():
            onboard_sponsor(
                user=request.user,
                institution=request.institution,
                ip_address=get_client_ip(request),
                **form.cleaned_data,
            )
            messages.success(request, _("Sponsor profile saved."))
            return redirect("sponsors:portal")
        return render(request, self.template_name, {"form": form}, status=400)


class SponsorManageQueueView(RoleRequiredMixin, ListView):
    """Coordinator/Admin queue to verify sponsors and track payment milestones."""

    required_roles = (ROLE_COORDINATOR, ROLE_ADMIN)
    template_name = "sponsors/manage_queue.html"
    context_object_name = "sponsors"

    def get_queryset(self):
        return get_visible_sponsors_for_user(self.request.user)

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        ctx["agreements"] = get_visible_agreements_for_user(self.request.user)
        ctx["milestones"] = get_visible_payment_milestones_for_user(self.request.user)
        return ctx


class SponsorVerifyActionView(RoleRequiredMixin, View):
    required_roles = (ROLE_COORDINATOR, ROLE_ADMIN)

    def post(self, request, pk):
        approve = request.POST.get("approve", "true").lower() == "true"
        verify_sponsor(
            sponsor_id=pk,
            actor=request.user,
            approve=approve,
            ip_address=get_client_ip(request),
        )
        messages.success(request, _("Sponsor verification status updated."))
        return redirect("sponsors:manage")


class AgreementCreateView(RoleRequiredMixin, View):
    required_roles = (ROLE_SPONSOR, ROLE_COORDINATOR, ROLE_ADMIN)
    template_name = "sponsors/agreement_form.html"

    def _get_sponsor(self, request):
        sponsor = get_visible_sponsors_for_user(request.user).first()
        if sponsor is None:
            raise PermissionDenied("Complete sponsor onboarding before creating an agreement.")
        return sponsor

    def get(self, request):
        self._get_sponsor(request)
        form = SponsorshipAgreementForm(
            problem_queryset=get_visible_problems_for_user(request.user)
        )
        return render(request, self.template_name, {"form": form})

    def post(self, request):
        sponsor = self._get_sponsor(request)
        form = SponsorshipAgreementForm(
            request.POST,
            request.FILES,
            problem_queryset=get_visible_problems_for_user(request.user),
        )
        if form.is_valid():
            try:
                create_sponsorship_agreement(
                    sponsor=sponsor,
                    problem_statement_id=form.cleaned_data["problem_statement"].id,
                    ip_terms=form.cleaned_data["ip_terms"],
                    total_amount=form.cleaned_data["total_amount"],
                    agreement_document=form.cleaned_data.get("agreement_document"),
                    status=form.cleaned_data["status"],
                    actor=request.user,
                    ip_address=get_client_ip(request),
                )
            except ValidationError as exc:
                form.add_error(None, exc)
            else:
                messages.success(request, _("Sponsorship agreement created."))
                return redirect("sponsors:portal")
        return render(request, self.template_name, {"form": form}, status=400)


class PaymentMilestoneCreateView(RoleRequiredMixin, View):
    required_roles = (ROLE_SPONSOR, ROLE_COORDINATOR, ROLE_ADMIN)
    template_name = "sponsors/milestone_form.html"

    def get(self, request, agreement_id):
        agreement = get_object_or_404(
            get_visible_agreements_for_user(request.user), pk=agreement_id
        )
        return render(
            request,
            self.template_name,
            {"form": PaymentMilestoneForm(), "agreement": agreement},
        )

    def post(self, request, agreement_id):
        agreement = get_object_or_404(
            get_visible_agreements_for_user(request.user), pk=agreement_id
        )
        form = PaymentMilestoneForm(request.POST)
        if form.is_valid():
            try:
                add_payment_milestone(
                    agreement_id=agreement.id,
                    actor=request.user,
                    ip_address=get_client_ip(request),
                    **form.cleaned_data,
                )
            except ValidationError as exc:
                form.add_error(None, exc)
            else:
                messages.success(request, _("Payment milestone added."))
                return redirect("sponsors:portal")
        return render(
            request, self.template_name, {"form": form, "agreement": agreement}, status=400
        )


class PaymentMilestonePaidView(RoleRequiredMixin, View):
    required_roles = (ROLE_COORDINATOR, ROLE_ADMIN)

    def post(self, request, pk):
        mark_payment_milestone_paid(
            milestone_id=pk,
            actor=request.user,
            reference_note=request.POST.get("reference_note", ""),
            ip_address=get_client_ip(request),
        )
        messages.success(request, _("Payment milestone marked as paid."))
        return redirect("sponsors:manage")


class AgreementDocumentDownloadView(RoleRequiredMixin, View):
    required_roles = (ROLE_SPONSOR, ROLE_COORDINATOR, ROLE_ADMIN, ROLE_HOD)

    def get(self, request, pk):
        agreement = get_object_or_404(get_visible_agreements_for_user(request.user), pk=pk)
        if not agreement.agreement_document:
            raise Http404("No agreement document uploaded.")
        return build_protected_file_response(
            agreement.agreement_document,
            filename=f"agreement-{agreement.id}.pdf",
        )
