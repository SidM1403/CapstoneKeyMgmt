from django.urls import path

from apps.evaluations.views import (
    ExaminerScoringQueueView,
    ModerationQueueView,
    ResolveModerationView,
    RubricListCreateView,
    SubmitEvaluationView,
    VivaScheduleIcsDownloadView,
    VivaScheduleListCreateView,
)

app_name = "evaluations"

urlpatterns = [
    path("", ExaminerScoringQueueView.as_view(), name="examiner_queue"),
    path("score/<uuid:allocation_id>/", SubmitEvaluationView.as_view(), name="submit_score"),
    path("rubrics/", RubricListCreateView.as_view(), name="rubrics"),
    path("vivas/", VivaScheduleListCreateView.as_view(), name="vivas"),
    path("vivas/<uuid:pk>/ics/", VivaScheduleIcsDownloadView.as_view(), name="viva_ics"),
    path("moderation/", ModerationQueueView.as_view(), name="moderation_queue"),
    path(
        "moderation/<uuid:pk>/resolve/", ResolveModerationView.as_view(), name="resolve_moderation"
    ),
]
