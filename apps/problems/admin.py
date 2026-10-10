from django.contrib import admin

from apps.problems.models import ProblemStatement


@admin.register(ProblemStatement)
class ProblemStatementAdmin(admin.ModelAdmin):
    list_display = (
        "title",
        "institution",
        "department",
        "status",
        "is_sponsored",
        "academic_year",
        "published_at",
    )
    list_filter = ("institution", "status", "department", "is_sponsored", "academic_year")
    search_fields = ("title", "description", "department")
