from django.urls import include, path
from rest_framework.routers import DefaultRouter

from apps.teams.api_views import TeamViewSet

router = DefaultRouter()
router.register("", TeamViewSet, basename="team")

urlpatterns = [
    path("", include(router.urls)),
]
