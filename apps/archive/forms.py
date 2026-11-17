"""Forms for Archival submission & Coordinator Showcase redaction settings."""

import json

from django import forms
from django.utils.translation import gettext_lazy as _

from apps.archive.services import ALLOWED_RESTRICTED_FIELDS


class ArchiveProjectForm(forms.Form):
    abstract = forms.CharField(
        widget=forms.Textarea(attrs={"rows": 5}),
        label=_("Project Abstract"),
    )
    keywords = forms.CharField(
        required=False,
        label=_("Keywords (comma-separated)"),
    )
    repository_url = forms.URLField(
        required=False,
        label=_("Repository URL"),
    )
    final_report = forms.FileField(
        required=False,
        label=_("Final Report (PDF)"),
    )
    outcomes_json = forms.CharField(
        required=False,
        initial="[]",
        widget=forms.Textarea(attrs={"rows": 3}),
        label=_("Outcomes JSON (publication/patent/product/startup)"),
    )

    def clean_outcomes_json(self):
        raw = (self.cleaned_data.get("outcomes_json") or "[]").strip()
        try:
            parsed = json.loads(raw)
        except json.JSONDecodeError as exc:
            raise forms.ValidationError(_("Outcomes must be valid JSON.")) from exc
        if not isinstance(parsed, list):
            raise forms.ValidationError(_("Outcomes must be a JSON list."))
        return parsed


class ShowcasePermissionForm(forms.Form):
    is_public = forms.BooleanField(required=False, label=_("Publish to Public Showcase"))
    restricted_fields = forms.MultipleChoiceField(
        required=False,
        choices=[(f, f) for f in sorted(ALLOWED_RESTRICTED_FIELDS)],
        widget=forms.CheckboxSelectMultiple,
        label=_("Restricted / Redacted Fields"),
    )
