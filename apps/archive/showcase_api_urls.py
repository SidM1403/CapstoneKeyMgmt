from django.urls import include, path
from rest_framework.routers import DefaultRouter

from apps.archive.api_views import PublicShowcaseViewSet

router = DefaultRouter()
router.register("", PublicShowcaseViewSet, basename="public-showcase")

urlpatterns = [
    path("", include(router.urls)),
]
