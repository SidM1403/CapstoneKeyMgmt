from django.urls import path

from apps.teams.views import (
    TeamCreateView,
    TeamDashboardView,
    TeamInvitationRespondView,
    TeamInviteView,
    TeamLockView,
    TeamRemoveMemberView,
)

app_name = "teams"

urlpatterns = [
    path("", TeamDashboardView.as_view(), name="dashboard"),
    path("create/", TeamCreateView.as_view(), name="create"),
    path("<uuid:pk>/invite/", TeamInviteView.as_view(), name="invite"),
    path("invitations/<uuid:pk>/respond/", TeamInvitationRespondView.as_view(), name="respond"),
    path(
        "<uuid:pk>/members/<uuid:student_id>/remove/",
        TeamRemoveMemberView.as_view(),
        name="remove_member",
    ),
    path("<uuid:pk>/lock/", TeamLockView.as_view(), name="lock"),
]
