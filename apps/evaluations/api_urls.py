from django.urls import include, path
from rest_framework.routers import DefaultRouter

from apps.evaluations.api_views import (
    EvaluationSummaryAPIView,
    EvaluationViewSet,
    ModerationViewSet,
    RubricViewSet,
    VivaScheduleViewSet,
)

router = DefaultRouter()
router.register("rubrics", RubricViewSet, basename="eval-rubric")
router.register("vivas", VivaScheduleViewSet, basename="eval-viva")
router.register("scores", EvaluationViewSet, basename="eval-score")
router.register("moderations", ModerationViewSet, basename="eval-moderation")

urlpatterns = [
    path("summary/<uuid:allocation_id>/", EvaluationSummaryAPIView.as_view(), name="eval-summary"),
    path("", include(router.urls)),
]
