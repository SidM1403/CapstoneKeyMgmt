from django.urls import path

from apps.accounts.views import (
    CoordinatorOnlyCheckView,
    LogoutView,
    MFASetupView,
    MFAVerifyView,
    PrivacyDashboardView,
    PrivacyDataExportView,
    PrivacyDeleteRequestView,
    ProfileView,
    RateLimitedLoginView,
    RoleDashboardView,
)

app_name = "accounts"

urlpatterns = [
    path("login/", RateLimitedLoginView.as_view(), name="login"),
    path("logout/", LogoutView.as_view(), name="logout"),
    path("dashboard/", RoleDashboardView.as_view(), name="dashboard"),
    path("profile/", ProfileView.as_view(), name="profile"),
    path("coordinator/", CoordinatorOnlyCheckView.as_view(), name="coordinator_panel"),
    path("mfa/setup/", MFASetupView.as_view(), name="mfa_setup"),
    path("mfa/verify/", MFAVerifyView.as_view(), name="mfa_verify"),
    path("privacy/", PrivacyDashboardView.as_view(), name="privacy"),
    path("privacy/export/", PrivacyDataExportView.as_view(), name="privacy_export"),
    path("privacy/delete-request/", PrivacyDeleteRequestView.as_view(), name="privacy_delete"),
]
