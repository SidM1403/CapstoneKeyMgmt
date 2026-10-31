"""Forms for Supervision Meeting Logs and Repository Linking."""

from django import forms
from django.utils.translation import gettext_lazy as _

from apps.supervision.models import MeetingLog, ProjectRepositoryLink


class MeetingScheduleForm(forms.Form):
    allocation_id = forms.UUIDField(
        label=_("Project Allocation"),
        widget=forms.Select(
            attrs={"class": "w-full px-3 py-2 border border-slate-300 rounded-md text-sm bg-white"}
        ),
    )
    scheduled_at = forms.DateTimeField(
        label=_("Scheduled Date & Time"),
        widget=forms.DateTimeInput(
            attrs={
                "type": "datetime-local",
                "class": "w-full px-3 py-2 border border-slate-300 rounded-md text-sm",
            }
        ),
    )
    agenda = forms.CharField(
        widget=forms.Textarea(
            attrs={
                "rows": 2,
                "class": "w-full px-3 py-2 border border-slate-300 rounded-md text-sm",
            }
        ),
    )

    def __init__(self, *args, allocation_choices=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["allocation_id"].widget.choices = allocation_choices or []


class MeetingNotesForm(forms.Form):
    notes = forms.CharField(
        widget=forms.Textarea(
            attrs={
                "rows": 2,
                "class": "w-full px-3 py-2 border border-slate-300 rounded-md text-sm",
            }
        ),
    )
    action_items_text = forms.CharField(
        required=False,
        label=_("Action Items (one per line)"),
        widget=forms.Textarea(
            attrs={
                "rows": 2,
                "class": "w-full px-3 py-2 border border-slate-300 rounded-md text-sm",
            }
        ),
    )
    status = forms.ChoiceField(
        choices=MeetingLog.Status.choices,
        initial=MeetingLog.Status.COMPLETED,
        widget=forms.Select(
            attrs={"class": "px-3 py-2 border border-slate-300 rounded-md text-sm bg-white"}
        ),
    )


class SupervisorFeedbackForm(forms.Form):
    supervisor_feedback = forms.CharField(
        widget=forms.Textarea(
            attrs={
                "rows": 2,
                "class": "w-full px-3 py-2 border border-slate-300 rounded-md text-sm",
            }
        ),
    )


class RepositoryLinkForm(forms.Form):
    allocation_id = forms.UUIDField(
        label=_("Project Allocation"),
        widget=forms.Select(
            attrs={"class": "w-full px-3 py-2 border border-slate-300 rounded-md text-sm bg-white"}
        ),
    )
    provider = forms.ChoiceField(
        choices=ProjectRepositoryLink.Provider.choices,
        widget=forms.Select(
            attrs={"class": "w-full px-3 py-2 border border-slate-300 rounded-md text-sm bg-white"}
        ),
    )
    repo_url = forms.URLField(
        label=_("Repository URL"),
        widget=forms.URLInput(
            attrs={
                "placeholder": "https://github.com/org/capstone-repo",
                "class": "w-full px-3 py-2 border border-slate-300 rounded-md text-sm",
            }
        ),
    )
    access_token = forms.CharField(
        required=False,
        label=_("Optional Personal Access Token (stored encrypted)"),
        widget=forms.PasswordInput(
            attrs={"class": "w-full px-3 py-2 border border-slate-300 rounded-md text-sm"}
        ),
    )

    def __init__(self, *args, allocation_choices=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["allocation_id"].widget.choices = allocation_choices or []
