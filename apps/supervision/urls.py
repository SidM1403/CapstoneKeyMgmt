from django.urls import path

from apps.supervision.views import (
    MeetingFeedbackView,
    MeetingNotesView,
    MeetingScheduleView,
    RepositoryLinkView,
    SupervisionDashboardView,
)

app_name = "supervision"

urlpatterns = [
    path("", SupervisionDashboardView.as_view(), name="dashboard"),
    path("meetings/schedule/", MeetingScheduleView.as_view(), name="schedule_meeting"),
    path("meetings/<uuid:pk>/notes/", MeetingNotesView.as_view(), name="record_notes"),
    path("meetings/<uuid:pk>/feedback/", MeetingFeedbackView.as_view(), name="add_feedback"),
    path("repositories/link/", RepositoryLinkView.as_view(), name="link_repository"),
]
