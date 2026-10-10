from django.urls import path

from apps.problems.views import (
    CurationQueueView,
    ProblemCreateView,
    ProblemDetailView,
    ProblemEditView,
    ProblemMarketplaceView,
    ProblemWorkflowActionView,
)

app_name = "problems"

urlpatterns = [
    path("", ProblemMarketplaceView.as_view(), name="list"),
    path("new/", ProblemCreateView.as_view(), name="create"),
    path("curation/", CurationQueueView.as_view(), name="curation"),
    path("<uuid:pk>/", ProblemDetailView.as_view(), name="detail"),
    path("<uuid:pk>/edit/", ProblemEditView.as_view(), name="edit"),
    path("<uuid:pk>/<str:action>/", ProblemWorkflowActionView.as_view(), name="workflow"),
]
