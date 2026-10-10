"""DRF serializers for sponsor onboarding, agreements, and payment milestones."""

from rest_framework import serializers

from apps.common.storage import validate_uploaded_file
from apps.sponsors.models import PaymentMilestone, Sponsor, SponsorshipAgreement
from apps.sponsors.services import AGREEMENT_ALLOWED_MIMES, AGREEMENT_MAX_BYTES


class SponsorSerializer(serializers.ModelSerializer):
    class Meta:
        model = Sponsor
        fields = [
            "id",
            "company_name",
            "website",
            "industry",
            "tax_or_registration_id",
            "is_verified",
            "verified_at",
            "created_at",
        ]
        read_only_fields = ["id", "is_verified", "verified_at", "created_at"]


class PaymentMilestoneSerializer(serializers.ModelSerializer):
    class Meta:
        model = PaymentMilestone
        fields = ["id", "agreement", "title", "amount", "due_date", "paid_at", "reference_note"]
        read_only_fields = ["id", "paid_at"]


class SponsorshipAgreementSerializer(serializers.ModelSerializer):
    payment_milestones = PaymentMilestoneSerializer(many=True, read_only=True)

    class Meta:
        model = SponsorshipAgreement
        fields = [
            "id",
            "sponsor",
            "problem_statement",
            "ip_terms",
            "total_amount",
            "agreement_document",
            "signed_at",
            "status",
            "payment_milestones",
            "created_at",
        ]
        read_only_fields = ["id", "sponsor", "signed_at", "created_at"]

    def validate_agreement_document(self, value):
        if value:
            validate_uploaded_file(
                value,
                allowed_mimes=AGREEMENT_ALLOWED_MIMES,
                max_bytes=AGREEMENT_MAX_BYTES,
            )
        return value
