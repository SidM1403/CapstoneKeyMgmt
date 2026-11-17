from django.contrib import admin

from apps.archive.models import ArchiveEntry, ShowcasePermission


@admin.register(ArchiveEntry)
class ArchiveEntryAdmin(admin.ModelAdmin):
    list_display = ("allocation", "repository_url", "archived_at", "institution")
    list_filter = ("institution",)


@admin.register(ShowcasePermission)
class ShowcasePermissionAdmin(admin.ModelAdmin):
    list_display = ("archive_entry", "is_public", "approved_by", "approved_at")
    list_filter = ("is_public", "institution")
