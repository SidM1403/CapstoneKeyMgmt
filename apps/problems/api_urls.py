from rest_framework.routers import DefaultRouter

from apps.problems.api_views import ProblemStatementViewSet

router = DefaultRouter()
router.register("", ProblemStatementViewSet, basename="api-problems")

urlpatterns = router.urls
