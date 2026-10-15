"""Admin registrations for Team Formation."""

from django.contrib import admin

from apps.teams.models import Team, TeamInvitation, TeamMember


@admin.register(Team)
class TeamAdmin(admin.ModelAdmin):
    list_display = (
        "name",
        "academic_year",
        "leader",
        "status",
        "is_cross_department",
        "institution",
    )
    list_filter = ("status", "academic_year", "is_cross_department", "institution")
    search_fields = ("name", "leader__username")


@admin.register(TeamMember)
class TeamMemberAdmin(admin.ModelAdmin):
    list_display = ("student", "team", "role_in_team", "academic_year", "is_active")
    list_filter = ("role_in_team", "academic_year", "is_active")


@admin.register(TeamInvitation)
class TeamInvitationAdmin(admin.ModelAdmin):
    list_display = ("team", "invitee", "invited_by", "status", "created_at")
    list_filter = ("status", "institution")
