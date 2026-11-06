"""Admin registrations for Similarity Reports."""

from django.contrib import admin

from apps.similarity.models import SimilarityReport


@admin.register(SimilarityReport)
class SimilarityReportAdmin(admin.ModelAdmin):
    list_display = (
        "deliverable_version",
        "tool_used",
        "status",
        "similarity_score",
        "is_flagged",
        "review_status",
        "checked_at",
    )
    list_filter = ("status", "is_flagged", "review_status", "tool_used", "institution")
