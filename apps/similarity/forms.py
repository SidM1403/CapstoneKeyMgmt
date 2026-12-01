"""Forms for Similarity Review Queue decisions."""

from django import forms
from django.utils.translation import gettext_lazy as _

from apps.common.forms import FIELD_INPUT_COMPACT_CLASS
from apps.similarity.models import SimilarityReport


class SimilarityReviewForm(forms.Form):
    decision = forms.ChoiceField(
        choices=[
            (SimilarityReport.ReviewStatus.CLEARED, _("Clear Submission")),
            (SimilarityReport.ReviewStatus.CONFIRMED_PLAGIARISM, _("Confirm Plagiarism")),
        ],
        widget=forms.Select(attrs={"class": FIELD_INPUT_COMPACT_CLASS}),
    )
    notes = forms.CharField(
        required=False,
        widget=forms.Textarea(
            attrs={
                "rows": 2,
                "placeholder": _("Review notes..."),
                "class": f"w-full {FIELD_INPUT_COMPACT_CLASS}",
            }
        ),
    )
