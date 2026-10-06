"""Django Admin registrations for common models with immutable AuditLog."""

from django.contrib import admin

from apps.common.models import AuditLog, ConsentRecord, Institution, Notification


@admin.register(Institution)
class InstitutionAdmin(admin.ModelAdmin):
    list_display = ("name", "slug", "domain", "data_retention_years", "is_active")
    list_filter = ("is_active",)
    search_fields = ("name", "slug", "domain")


@admin.register(AuditLog)
class AuditLogAdmin(admin.ModelAdmin):
    list_display = ("timestamp", "institution", "actor_label", "action", "target_type", "target_id")
    list_filter = ("institution", "action", "target_type")
    readonly_fields = (
        "id",
        "institution",
        "actor",
        "actor_label",
        "action",
        "target_type",
        "target_id",
        "before",
        "after",
        "ip_address",
        "timestamp",
    )

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(ConsentRecord)
class ConsentRecordAdmin(admin.ModelAdmin):
    list_display = ("user", "institution", "purpose", "granted", "granted_at", "withdrawn_at")
    list_filter = ("institution", "purpose", "granted")


@admin.register(Notification)
class NotificationAdmin(admin.ModelAdmin):
    list_display = ("recipient", "event", "title", "is_read", "created_at")
    list_filter = ("institution", "event", "is_read")
