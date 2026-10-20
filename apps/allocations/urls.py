from django.urls import path

from apps.allocations.views import (
    AllocationAdjustView,
    AllocationConsoleView,
    AllocationListView,
    PreferenceSubmitView,
)

app_name = "allocations"

urlpatterns = [
    path("", AllocationListView.as_view(), name="list"),
    path("preferences/", PreferenceSubmitView.as_view(), name="preferences"),
    path("run/", AllocationConsoleView.as_view(), name="console"),
    path("<uuid:pk>/adjust/", AllocationAdjustView.as_view(), name="adjust"),
]
