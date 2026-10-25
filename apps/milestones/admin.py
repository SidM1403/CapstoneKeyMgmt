"""Admin registrations for Milestones and Immutable Deliverable Versions."""

from django.contrib import admin

from apps.milestones.models import Deliverable, DeliverableVersion, Milestone, MilestoneTemplate


@admin.register(MilestoneTemplate)
class MilestoneTemplateAdmin(admin.ModelAdmin):
    list_display = ("name", "programme", "is_active", "institution")
    list_filter = ("programme", "is_active", "institution")


@admin.register(Milestone)
class MilestoneAdmin(admin.ModelAdmin):
    list_display = ("title", "allocation", "due_date", "status", "institution")
    list_filter = ("status", "institution")


@admin.register(Deliverable)
class DeliverableAdmin(admin.ModelAdmin):
    list_display = ("title", "milestone", "deliverable_type", "institution")
    list_filter = ("deliverable_type", "institution")


@admin.register(DeliverableVersion)
class DeliverableVersionAdmin(admin.ModelAdmin):
    list_display = (
        "deliverable",
        "version_number",
        "submitted_by",
        "original_filename",
        "file_size",
        "submitted_at",
    )
    readonly_fields = (
        "institution",
        "deliverable",
        "submitted_by",
        "file",
        "original_filename",
        "file_size",
        "mime_type",
        "version_number",
        "submitted_at",
        "checksum",
    )

    def has_change_permission(self, request, obj=None) -> bool:
        return False

    def has_delete_permission(self, request, obj=None) -> bool:
        return False
