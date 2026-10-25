from django.urls import include, path
from rest_framework.routers import DefaultRouter

from apps.milestones.api_views import DeliverableViewSet, MilestoneViewSet

milestone_router = DefaultRouter()
milestone_router.register("", MilestoneViewSet, basename="milestone")

deliverable_router = DefaultRouter()
deliverable_router.register("", DeliverableViewSet, basename="deliverable")

milestone_urlpatterns = [path("", include(milestone_router.urls))]
deliverable_urlpatterns = [path("", include(deliverable_router.urls))]
