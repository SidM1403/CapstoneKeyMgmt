from django.contrib import admin
from django.contrib.auth.admin import UserAdmin

from apps.accounts.models import CustomUser


@admin.register(CustomUser)
class CustomUserAdmin(UserAdmin):
    list_display = (
        "username",
        "email",
        "institution",
        "department",
        "is_external",
        "is_anonymized",
        "is_active",
    )
    list_filter = ("institution", "is_external", "is_anonymized", "groups", "is_active")
    fieldsets = UserAdmin.fieldsets + (
        (
            "Institutional Profile",
            {
                "fields": (
                    "institution",
                    "phone",
                    "department",
                    "enrollment_number",
                    "expertise_areas",
                    "max_supervision_slots",
                    "is_external",
                    "is_anonymized",
                )
            },
        ),
    )
