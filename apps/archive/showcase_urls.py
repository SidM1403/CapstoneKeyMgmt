from django.urls import path

from apps.archive.views import PublicShowcaseDetailView, PublicShowcaseListView

app_name = "showcase"

urlpatterns = [
    path("", PublicShowcaseListView.as_view(), name="list"),
    path("<uuid:pk>/", PublicShowcaseDetailView.as_view(), name="detail"),
]
