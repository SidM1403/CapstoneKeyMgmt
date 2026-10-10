from django.contrib import admin

from apps.sponsors.models import PaymentMilestone, Sponsor, SponsorshipAgreement


@admin.register(Sponsor)
class SponsorAdmin(admin.ModelAdmin):
    list_display = ("company_name", "institution", "industry", "is_verified", "verified_at")
    list_filter = ("institution", "is_verified", "industry")
    search_fields = ("company_name", "industry")


@admin.register(SponsorshipAgreement)
class SponsorshipAgreementAdmin(admin.ModelAdmin):
    list_display = ("sponsor", "problem_statement", "total_amount", "status", "signed_at")
    list_filter = ("institution", "status")


@admin.register(PaymentMilestone)
class PaymentMilestoneAdmin(admin.ModelAdmin):
    list_display = ("title", "agreement", "amount", "due_date", "paid_at")
    list_filter = ("institution",)
