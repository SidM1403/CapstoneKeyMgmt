"""Forms for Rubric creation, Viva scheduling, and Moderation resolution."""

import json

from django import forms
from django.utils.translation import gettext_lazy as _

from apps.accounts.roles import ROLE_EXAMINER
from apps.accounts.services import get_users_by_role
from apps.allocations.models import ProjectAllocation
from apps.evaluations.models import Rubric, VivaSchedule


class RubricCreateForm(forms.Form):
    name = forms.CharField(max_length=150, label=_("Rubric Name"))
    programme = forms.CharField(max_length=120, label=_("Programme"))
    divergence_threshold_pct = forms.DecimalField(
        max_digits=5,
        decimal_places=2,
        initial="15.00",
        label=_("Divergence Threshold (%)"),
    )
    criteria_json = forms.CharField(
        widget=forms.Textarea(attrs={"rows": 5}),
        label=_("Criteria JSON"),
        initial=json.dumps(
            [
                {
                    "key": "problem_formulation",
                    "name": "Problem Formulation & Literature Review",
                    "description": "Clarity of scope and methodology",
                    "max_score": "25.00",
                    "weight": "0.25",
                },
                {
                    "key": "implementation",
                    "name": "Technical Implementation",
                    "description": "Architecture, modularity, and code quality",
                    "max_score": "50.00",
                    "weight": "0.50",
                },
                {
                    "key": "presentation",
                    "name": "Viva & Documentation",
                    "description": "Report clarity and defense quality",
                    "max_score": "25.00",
                    "weight": "0.25",
                },
            ],
            indent=2,
        ),
    )

    def clean_criteria_json(self):
        raw = self.cleaned_data["criteria_json"]
        try:
            parsed = json.loads(raw)
        except json.JSONDecodeError as exc:
            raise forms.ValidationError(_("Criteria must be valid JSON.")) from exc
        if not isinstance(parsed, list):
            raise forms.ValidationError(_("Criteria JSON must be a list of criterion objects."))
        return parsed


class VivaScheduleForm(forms.Form):
    allocation_id = forms.ChoiceField(label=_("Allocated Project"))
    scheduled_at = forms.DateTimeField(
        label=_("Scheduled Date & Time"),
        widget=forms.DateTimeInput(attrs={"type": "datetime-local"}),
    )
    venue = forms.CharField(max_length=255, label=_("Venue / Meeting Link"))
    examiner_ids = forms.MultipleChoiceField(
        label=_("Assigned Examiners"),
        widget=forms.SelectMultiple,
    )
    notes = forms.CharField(required=False, widget=forms.Textarea(attrs={"rows": 2}))

    def __init__(self, *args, institution_id=None, **kwargs):
        super().__init__(*args, **kwargs)
        if institution_id:
            allocs = (
                ProjectAllocation.objects.for_institution(institution_id)
                .select_related("team", "problem_statement")
                .order_by("team__name")
            )
            self.fields["allocation_id"].choices = [
                (str(a.id), f"{a.team.name} — {a.problem_statement.title}") for a in allocs
            ]
            examiners = get_users_by_role(institution_id=institution_id, role_name=ROLE_EXAMINER)
            self.fields["examiner_ids"].choices = [
                (str(u.id), u.get_full_name() or u.username) for u in examiners
            ]
        else:
            self.fields["allocation_id"].choices = []
            self.fields["examiner_ids"].choices = []


class ModerationResolveForm(forms.Form):
    moderated_score = forms.DecimalField(
        max_digits=6,
        decimal_places=2,
        label=_("Final Moderated Score"),
    )
    resolution = forms.CharField(
        widget=forms.Textarea(attrs={"rows": 2}),
        label=_("Moderation Justification"),
    )


__all__ = [
    "ModerationResolveForm",
    "Rubric",
    "RubricCreateForm",
    "VivaSchedule",
    "VivaScheduleForm",
]
