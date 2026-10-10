from rest_framework.routers import DefaultRouter

from apps.sponsors.api_views import (
    PaymentMilestoneViewSet,
    SponsorshipAgreementViewSet,
    SponsorViewSet,
)

router = DefaultRouter()
router.register("agreements", SponsorshipAgreementViewSet, basename="api-sponsorship-agreements")
router.register("milestones", PaymentMilestoneViewSet, basename="api-payment-milestones")
router.register("", SponsorViewSet, basename="api-sponsors")

urlpatterns = router.urls
