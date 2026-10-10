"""Forms with input validation for sponsor onboarding, agreements, and payments."""

from django import forms

from apps.common.storage import validate_uploaded_file
from apps.sponsors.models import PaymentMilestone, Sponsor, SponsorshipAgreement
from apps.sponsors.services import AGREEMENT_ALLOWED_MIMES, AGREEMENT_MAX_BYTES


class SponsorOnboardingForm(forms.ModelForm):
    class Meta:
        model = Sponsor
        fields = ["company_name", "industry", "website", "tax_or_registration_id"]


class SponsorshipAgreementForm(forms.ModelForm):
    class Meta:
        model = SponsorshipAgreement
        fields = ["problem_statement", "ip_terms", "total_amount", "agreement_document", "status"]

    def __init__(self, *args, problem_queryset=None, **kwargs):
        super().__init__(*args, **kwargs)
        if problem_queryset is not None:
            self.fields["problem_statement"].queryset = problem_queryset

    def clean_agreement_document(self):
        uploaded = self.cleaned_data.get("agreement_document")
        if uploaded:
            validate_uploaded_file(
                uploaded,
                allowed_mimes=AGREEMENT_ALLOWED_MIMES,
                max_bytes=AGREEMENT_MAX_BYTES,
            )
        return uploaded


class PaymentMilestoneForm(forms.ModelForm):
    class Meta:
        model = PaymentMilestone
        fields = ["title", "amount", "due_date", "reference_note"]
        widgets = {
            "due_date": forms.DateInput(attrs={"type": "date"}),
        }
