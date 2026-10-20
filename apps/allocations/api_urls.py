from django.urls import include, path
from rest_framework.routers import DefaultRouter

from apps.allocations.api_views import ProjectAllocationViewSet

router = DefaultRouter()
router.register("", ProjectAllocationViewSet, basename="allocation")

urlpatterns = [
    path("", include(router.urls)),
]
