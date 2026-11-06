from django.urls import include, path
from rest_framework.routers import DefaultRouter

from apps.similarity.api_views import SimilarityReportViewSet

router = DefaultRouter()
router.register("", SimilarityReportViewSet, basename="similarity-report")

urlpatterns = [
    path("", include(router.urls)),
]
