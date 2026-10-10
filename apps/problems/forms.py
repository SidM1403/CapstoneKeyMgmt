"""Forms for problem statement submission and curation."""

from django import forms

from apps.problems.models import ProblemStatement


def _split_csv(raw: str) -> list[str]:
    return [item.strip() for item in raw.split(",") if item.strip()]


class ProblemStatementForm(forms.ModelForm):
    tags_input = forms.CharField(
        required=False,
        label="Tags (comma-separated)",
        help_text="e.g. AI, Healthcare, Cloud",
    )
    required_skills_input = forms.CharField(
        required=False,
        label="Required Skills (comma-separated)",
        help_text="e.g. Python, Django, PostgreSQL",
    )

    class Meta:
        model = ProblemStatement
        fields = [
            "title",
            "description",
            "department",
            "min_team_size",
            "max_team_size",
            "academic_year",
        ]
        widgets = {
            "description": forms.Textarea(attrs={"rows": 5}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        if self.instance and self.instance.pk:
            self.fields["tags_input"].initial = ", ".join(self.instance.tags or [])
            self.fields["required_skills_input"].initial = ", ".join(
                self.instance.required_skills or []
            )

    def clean(self):
        cleaned = super().clean()
        min_size = cleaned.get("min_team_size")
        max_size = cleaned.get("max_team_size")
        if min_size is not None and max_size is not None and min_size > max_size:
            raise forms.ValidationError("Minimum team size cannot exceed maximum team size.")
        cleaned["tags"] = _split_csv(cleaned.get("tags_input", ""))
        cleaned["required_skills"] = _split_csv(cleaned.get("required_skills_input", ""))
        return cleaned
