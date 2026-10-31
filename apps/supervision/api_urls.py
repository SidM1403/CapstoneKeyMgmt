from django.urls import include, path
from rest_framework.routers import DefaultRouter

from apps.supervision.api_views import MeetingLogViewSet, RepositoryLinkViewSet

router = DefaultRouter()
router.register("meetings", MeetingLogViewSet, basename="meeting")
router.register("repositories", RepositoryLinkViewSet, basename="repository")

urlpatterns = [
    path("", include(router.urls)),
]
