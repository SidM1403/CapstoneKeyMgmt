from django.contrib import admin
from django.urls import include, path
from drf_spectacular.views import SpectacularAPIView, SpectacularSwaggerView

from apps.common.views import HomeView
from apps.milestones.api_urls import deliverable_urlpatterns, milestone_urlpatterns

urlpatterns = [
    path("admin/", admin.site.urls),
    path("i18n/", include("django.conf.urls.i18n")),
    path("accounts/", include("apps.accounts.urls")),
    path("accounts/sso/", include("allauth.urls")),
    path("problems/", include("apps.problems.urls")),
    path("sponsors/", include("apps.sponsors.urls")),
    path("teams/", include("apps.teams.urls")),
    path("allocations/", include("apps.allocations.urls")),
    path("milestones/", include("apps.milestones.urls")),
    path("supervision/", include("apps.supervision.urls")),
    path("similarity/", include("apps.similarity.urls")),
    path("evaluations/", include("apps.evaluations.urls")),
    path("archive/", include("apps.archive.urls")),
    path("showcase/", include("apps.archive.showcase_urls")),
    path("dashboards/", include("apps.dashboards.urls")),
    path(
        "api/v1/",
        include(
            [
                path("problems/", include("apps.problems.api_urls")),
                path("sponsors/", include("apps.sponsors.api_urls")),
                path("teams/", include("apps.teams.api_urls")),
                path("allocations/", include("apps.allocations.api_urls")),
                path("milestones/", include(milestone_urlpatterns)),
                path("deliverables/", include(deliverable_urlpatterns)),
                path("supervision/", include("apps.supervision.api_urls")),
                path("similarity/", include("apps.similarity.api_urls")),
                path("evaluations/", include("apps.evaluations.api_urls")),
                path("archive/", include("apps.archive.api_urls")),
                path("showcase/", include("apps.archive.showcase_api_urls")),
                path("dashboards/", include("apps.dashboards.api_urls")),
                path("schema/", SpectacularAPIView.as_view(), name="api-schema"),
                path(
                    "docs/",
                    SpectacularSwaggerView.as_view(url_name="api-schema"),
                    name="api-docs",
                ),
            ]
        ),
    ),
    path("", include("apps.common.health_urls")),
    path("", HomeView.as_view(), name="home"),
]
