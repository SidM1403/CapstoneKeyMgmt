"""Forms for Team Preferences, Allocation Engine Console, and Manual Overrides."""

from django import forms
from django.utils.translation import gettext_lazy as _


class RunAllocationForm(forms.Form):
    academic_year = forms.CharField(
        max_length=9,
        initial="2025-2026",
        widget=forms.TextInput(
            attrs={"class": "px-3 py-2 border border-slate-300 rounded-md text-sm w-36"}
        ),
    )
    dry_run = forms.BooleanField(
        required=False,
        initial=True,
        label=_("Dry-run preview (no DB writes)"),
        widget=forms.CheckboxInput(attrs={"class": "h-4 w-4 text-blue-600 rounded"}),
    )
    allow_unranked_fallback = forms.BooleanField(
        required=False,
        initial=True,
        label=_("Allow fallback assignment to unranked published problems"),
        widget=forms.CheckboxInput(attrs={"class": "h-4 w-4 text-blue-600 rounded"}),
    )


class AdjustAllocationForm(forms.Form):
    new_problem_id = forms.UUIDField(
        required=False,
        label=_("Problem Statement"),
        widget=forms.Select(
            attrs={"class": "w-full px-3 py-2 border border-slate-300 rounded-md text-sm bg-white"}
        ),
    )
    new_supervisor_id = forms.UUIDField(
        required=False,
        label=_("Supervisor"),
        widget=forms.Select(
            attrs={"class": "w-full px-3 py-2 border border-slate-300 rounded-md text-sm bg-white"}
        ),
    )
    notes = forms.CharField(
        required=False,
        widget=forms.Textarea(
            attrs={
                "rows": 3,
                "class": "w-full px-3 py-2 border border-slate-300 rounded-md text-sm",
                "placeholder": _("Reason for manual override..."),
            }
        ),
    )

    def __init__(self, *args, problem_choices=None, supervisor_choices=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["new_problem_id"].widget.choices = [
            ("", _("Keep current problem")),
            *(problem_choices or []),
        ]
        self.fields["new_supervisor_id"].widget.choices = [
            ("", _("Keep current supervisor")),
            *(supervisor_choices or []),
        ]
