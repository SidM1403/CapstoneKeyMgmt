from django.urls import path

from apps.similarity.views import (
    SimilarityQueueView,
    SimilarityReportDownloadView,
    SimilarityReviewActionView,
    SimilarityTriggerCheckView,
)

app_name = "similarity"

urlpatterns = [
    path("", SimilarityQueueView.as_view(), name="queue"),
    path("trigger/<uuid:version_id>/", SimilarityTriggerCheckView.as_view(), name="trigger"),
    path("<uuid:pk>/review/", SimilarityReviewActionView.as_view(), name="review"),
    path("<uuid:pk>/download/", SimilarityReportDownloadView.as_view(), name="download"),
]
