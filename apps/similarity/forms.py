"""Forms for Similarity Review Queue decisions."""

from django import forms
from django.utils.translation import gettext_lazy as _

from apps.similarity.models import SimilarityReport


class SimilarityReviewForm(forms.Form):
    decision = forms.ChoiceField(
        choices=[
            (SimilarityReport.ReviewStatus.CLEARED, _("Clear Submission")),
            (SimilarityReport.ReviewStatus.CONFIRMED_PLAGIARISM, _("Confirm Plagiarism")),
        ],
        widget=forms.Select(
            attrs={"class": "px-2.5 py-1.5 border border-slate-300 rounded text-xs bg-white"}
        ),
    )
    notes = forms.CharField(
        required=False,
        widget=forms.Textarea(
            attrs={
                "rows": 2,
                "placeholder": _("Review notes..."),
                "class": "w-full px-2.5 py-1.5 border border-slate-300 rounded text-xs",
            }
        ),
    )
