from django.urls import path

from apps.archive.views import (
    ArchiveCreateView,
    ArchiveDetailView,
    ArchiveListView,
    ShowcasePermissionUpdateView,
)

app_name = "archive"

urlpatterns = [
    path("", ArchiveListView.as_view(), name="list"),
    path("create/<uuid:allocation_id>/", ArchiveCreateView.as_view(), name="create"),
    path("<uuid:pk>/", ArchiveDetailView.as_view(), name="detail"),
    path("<uuid:pk>/permission/", ShowcasePermissionUpdateView.as_view(), name="permission"),
]
