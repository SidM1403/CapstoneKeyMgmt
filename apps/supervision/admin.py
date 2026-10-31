"""Admin registrations for Supervision Meeting Logs and Repository Links."""

from django.contrib import admin

from apps.supervision.models import MeetingLog, ProjectRepositoryLink


@admin.register(MeetingLog)
class MeetingLogAdmin(admin.ModelAdmin):
    list_display = ("allocation", "scheduled_at", "status", "created_by", "institution")
    list_filter = ("status", "institution")


@admin.register(ProjectRepositoryLink)
class ProjectRepositoryLinkAdmin(admin.ModelAdmin):
    list_display = ("allocation", "provider", "repo_url", "sync_status", "last_synced_at")
    list_filter = ("provider", "sync_status", "institution")
    exclude = ("access_token",)
