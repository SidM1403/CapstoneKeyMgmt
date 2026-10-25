from django.urls import path

from apps.milestones.views import (
    DeliverableSubmitView,
    DeliverableVersionDownloadView,
    MilestoneApplyTemplateView,
    MilestoneApproveView,
    MilestoneBoardView,
    MilestoneCreateView,
)

app_name = "milestones"

urlpatterns = [
    path("", MilestoneBoardView.as_view(), name="board"),
    path("apply-template/", MilestoneApplyTemplateView.as_view(), name="apply_template"),
    path("create/", MilestoneCreateView.as_view(), name="create"),
    path("<uuid:pk>/approve/", MilestoneApproveView.as_view(), name="approve"),
    path("deliverables/<uuid:pk>/submit/", DeliverableSubmitView.as_view(), name="submit"),
    path("versions/<uuid:pk>/download/", DeliverableVersionDownloadView.as_view(), name="download"),
]
