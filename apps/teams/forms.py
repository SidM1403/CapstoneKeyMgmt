"""Django forms for Team Formation and Invitations."""

from django import forms
from django.utils.translation import gettext_lazy as _

from apps.teams.models import Team


class TeamCreateForm(forms.ModelForm):
    """Form for creating a student capstone team."""

    class Meta:
        model = Team
        fields = ["name", "academic_year"]
        widgets = {
            "name": forms.TextInput(
                attrs={
                    "class": "w-full px-3 py-2 border border-slate-300 rounded-md text-sm",
                    "placeholder": _("e.g. Quantum Coders"),
                }
            ),
            "academic_year": forms.TextInput(
                attrs={
                    "class": "w-full px-3 py-2 border border-slate-300 rounded-md text-sm",
                    "placeholder": "2025-2026",
                }
            ),
        }


class TeamInviteForm(forms.Form):
    """Form allowing a team leader to invite an eligible student."""

    invitee_id = forms.UUIDField(
        label=_("Select Student"),
        widget=forms.Select(
            attrs={"class": "w-full px-3 py-2 border border-slate-300 rounded-md text-sm bg-white"}
        ),
    )

    def __init__(self, *args, eligible_students=None, **kwargs):
        super().__init__(*args, **kwargs)
        choices = [("", _("Choose a student..."))]
        if eligible_students is not None:
            choices.extend(
                (
                    str(student.id),
                    f"{student.get_full_name() or student.username} "
                    f"({student.department or 'General'})",
                )
                for student in eligible_students
            )
        self.fields["invitee_id"].widget.choices = choices
