"""Django forms for Team Formation and Invitations."""

from django import forms
from django.utils.translation import gettext_lazy as _

from apps.common.forms import FIELD_INPUT_CLASS
from apps.teams.models import Team


class TeamCreateForm(forms.ModelForm):
    """Form for creating a student capstone team."""

    class Meta:
        model = Team
        fields = ["name", "academic_year"]
        widgets = {
            "name": forms.TextInput(
                attrs={
                    "class": FIELD_INPUT_CLASS,
                    "placeholder": _("e.g. Quantum Coders"),
                }
            ),
            "academic_year": forms.TextInput(
                attrs={
                    "class": FIELD_INPUT_CLASS,
                    "placeholder": "2026-27",
                }
            ),
        }


class TeamInviteForm(forms.Form):
    """Form allowing a team leader to invite an eligible student."""

    invitee_id = forms.UUIDField(
        label=_("Select Student"),
        widget=forms.Select(attrs={"class": FIELD_INPUT_CLASS}),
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
