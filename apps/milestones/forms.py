"""Forms for Milestone management and Deliverable uploads."""

from django import forms
from django.utils.translation import gettext_lazy as _

from apps.milestones.models import Deliverable


class ApplyTemplateForm(forms.Form):
    allocation_id = forms.UUIDField(
        label=_("Project Allocation"),
        widget=forms.Select(
            attrs={"class": "w-full px-3 py-2 border border-slate-300 rounded-md text-sm bg-white"}
        ),
    )
    template_id = forms.UUIDField(
        label=_("Milestone Template"),
        widget=forms.Select(
            attrs={"class": "w-full px-3 py-2 border border-slate-300 rounded-md text-sm bg-white"}
        ),
    )
    start_date = forms.DateField(
        label=_("Cohort Start Date"),
        widget=forms.DateInput(
            attrs={
                "type": "date",
                "class": "w-full px-3 py-2 border border-slate-300 rounded-md text-sm",
            }
        ),
    )

    def __init__(self, *args, allocation_choices=None, template_choices=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["allocation_id"].widget.choices = allocation_choices or []
        self.fields["template_id"].widget.choices = template_choices or []


class MilestoneCreateForm(forms.Form):
    allocation_id = forms.UUIDField(
        label=_("Project Allocation"),
        widget=forms.Select(
            attrs={"class": "w-full px-3 py-2 border border-slate-300 rounded-md text-sm bg-white"}
        ),
    )
    title = forms.CharField(
        max_length=200,
        widget=forms.TextInput(
            attrs={"class": "w-full px-3 py-2 border border-slate-300 rounded-md text-sm"}
        ),
    )
    description = forms.CharField(
        required=False,
        widget=forms.Textarea(
            attrs={
                "rows": 2,
                "class": "w-full px-3 py-2 border border-slate-300 rounded-md text-sm",
            }
        ),
    )
    due_date = forms.DateField(
        widget=forms.DateInput(
            attrs={
                "type": "date",
                "class": "w-full px-3 py-2 border border-slate-300 rounded-md text-sm",
            }
        ),
    )
    deliverable_title = forms.CharField(
        max_length=200,
        label=_("Deliverable Title"),
        widget=forms.TextInput(
            attrs={"class": "w-full px-3 py-2 border border-slate-300 rounded-md text-sm"}
        ),
    )
    deliverable_type = forms.ChoiceField(
        choices=Deliverable.DeliverableType.choices,
        widget=forms.Select(
            attrs={"class": "w-full px-3 py-2 border border-slate-300 rounded-md text-sm bg-white"}
        ),
    )

    def __init__(self, *args, allocation_choices=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["allocation_id"].widget.choices = allocation_choices or []


class DeliverableSubmitForm(forms.Form):
    """Upload form strictly limited to the artifact file; timestamps/versions are server-only."""

    file = forms.FileField(
        label=_("Upload Deliverable File (PDF, DOCX, PPTX, ZIP, PNG/JPG — max 50 MB)"),
    )
