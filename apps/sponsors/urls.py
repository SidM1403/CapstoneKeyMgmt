from django.urls import path

from apps.sponsors.views import (
    AgreementCreateView,
    AgreementDocumentDownloadView,
    PaymentMilestoneCreateView,
    PaymentMilestonePaidView,
    SponsorManageQueueView,
    SponsorOnboardView,
    SponsorPortalView,
    SponsorVerifyActionView,
)

app_name = "sponsors"

urlpatterns = [
    path("", SponsorPortalView.as_view(), name="portal"),
    path("onboard/", SponsorOnboardView.as_view(), name="onboard"),
    path("manage/", SponsorManageQueueView.as_view(), name="manage"),
    path("<uuid:pk>/verify/", SponsorVerifyActionView.as_view(), name="verify"),
    path("agreements/new/", AgreementCreateView.as_view(), name="agreement_create"),
    path(
        "agreements/<uuid:pk>/download/",
        AgreementDocumentDownloadView.as_view(),
        name="agreement_download",
    ),
    path(
        "agreements/<uuid:agreement_id>/milestones/new/",
        PaymentMilestoneCreateView.as_view(),
        name="milestone_create",
    ),
    path("milestones/<uuid:pk>/paid/", PaymentMilestonePaidView.as_view(), name="milestone_paid"),
]
