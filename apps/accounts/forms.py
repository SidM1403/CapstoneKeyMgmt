"""Forms for authentication, MFA verification, and DPDP consent management."""

from django import forms
from django.contrib.auth.forms import AuthenticationForm

from apps.common.models import ConsentRecord


class LoginForm(AuthenticationForm):
    """Styled authentication form."""

    username = forms.CharField(
        max_length=150,
        widget=forms.TextInput(attrs={"autocomplete": "username", "class": "input-field"}),
    )
    password = forms.CharField(
        widget=forms.PasswordInput(
            attrs={"autocomplete": "current-password", "class": "input-field"}
        ),
    )


class TOTPTokenForm(forms.Form):
    """6-digit TOTP verification form."""

    token = forms.CharField(
        min_length=6,
        max_length=8,
        widget=forms.TextInput(
            attrs={"inputmode": "numeric", "autocomplete": "one-time-code", "placeholder": "123456"}
        ),
    )

    def clean_token(self) -> str:
        return self.cleaned_data["token"].strip().replace(" ", "")


class ConsentUpdateForm(forms.Form):
    """DPDP Act 2023 consent toggle form."""

    purpose = forms.ChoiceField(choices=ConsentRecord.Purpose.choices)
    granted = forms.BooleanField(required=False)


class ProfileUpdateForm(forms.Form):
    """Self-service profile update form (restricted to non-privileged fields)."""

    first_name = forms.CharField(max_length=150, required=False)
    last_name = forms.CharField(max_length=150, required=False)
    phone = forms.CharField(max_length=20, required=False)
    department = forms.CharField(max_length=100, required=False)
    expertise_areas = forms.CharField(
        required=False,
        help_text="Comma-separated expertise tags",
    )

    def clean_expertise_areas(self) -> list[str]:
        raw = self.cleaned_data.get("expertise_areas", "")
        return [item.strip() for item in raw.split(",") if item.strip()]
