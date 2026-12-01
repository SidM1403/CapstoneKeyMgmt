"""Forms for Supervision Meeting Logs and Repository Linking."""

from django import forms
from django.utils.translation import gettext_lazy as _

from apps.common.forms import FIELD_INPUT_CLASS, FIELD_INPUT_COMPACT_CLASS
from apps.supervision.models import MeetingLog, ProjectRepositoryLink


class MeetingScheduleForm(forms.Form):
    allocation_id = forms.UUIDField(
        label=_("Project Allocation"),
        widget=forms.Select(attrs={"class": FIELD_INPUT_CLASS}),
    )
    scheduled_at = forms.DateTimeField(
        label=_("Scheduled Date & Time"),
        widget=forms.DateTimeInput(attrs={"type": "datetime-local", "class": FIELD_INPUT_CLASS}),
    )
    agenda = forms.CharField(
        widget=forms.Textarea(attrs={"rows": 2, "class": FIELD_INPUT_CLASS}),
    )

    def __init__(self, *args, allocation_choices=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["allocation_id"].widget.choices = allocation_choices or []


class MeetingNotesForm(forms.Form):
    notes = forms.CharField(
        widget=forms.Textarea(attrs={"rows": 2, "class": FIELD_INPUT_CLASS}),
    )
    action_items_text = forms.CharField(
        required=False,
        label=_("Action Items (one per line)"),
        widget=forms.Textarea(attrs={"rows": 2, "class": FIELD_INPUT_CLASS}),
    )
    status = forms.ChoiceField(
        choices=MeetingLog.Status.choices,
        initial=MeetingLog.Status.COMPLETED,
        widget=forms.Select(attrs={"class": FIELD_INPUT_COMPACT_CLASS}),
    )


class SupervisorFeedbackForm(forms.Form):
    supervisor_feedback = forms.CharField(
        widget=forms.Textarea(attrs={"rows": 2, "class": FIELD_INPUT_CLASS}),
    )


class RepositoryLinkForm(forms.Form):
    allocation_id = forms.UUIDField(
        label=_("Project Allocation"),
        widget=forms.Select(attrs={"class": FIELD_INPUT_CLASS}),
    )
    provider = forms.ChoiceField(
        choices=ProjectRepositoryLink.Provider.choices,
        widget=forms.Select(attrs={"class": FIELD_INPUT_CLASS}),
    )
    repo_url = forms.URLField(
        label=_("Repository URL"),
        widget=forms.URLInput(
            attrs={
                "placeholder": "https://github.com/org/capstone-repo",
                "class": FIELD_INPUT_CLASS,
            }
        ),
    )
    access_token = forms.CharField(
        required=False,
        label=_("Optional Personal Access Token (stored encrypted)"),
        widget=forms.PasswordInput(attrs={"class": FIELD_INPUT_CLASS}),
    )

    def __init__(self, *args, allocation_choices=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["allocation_id"].widget.choices = allocation_choices or []
