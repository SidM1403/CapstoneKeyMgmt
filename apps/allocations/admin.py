"""Admin registrations for Allocations."""

from django.contrib import admin

from apps.allocations.models import ProjectAllocation, TeamPreference


@admin.register(TeamPreference)
class TeamPreferenceAdmin(admin.ModelAdmin):
    list_display = ("team", "rank", "problem_statement", "submitted_at")
    list_filter = ("institution",)


@admin.register(ProjectAllocation)
class ProjectAllocationAdmin(admin.ModelAdmin):
    list_display = (
        "team",
        "problem_statement",
        "supervisor",
        "academic_year",
        "allocation_method",
        "match_score",
        "status",
    )
    list_filter = ("academic_year", "allocation_method", "status", "institution")
