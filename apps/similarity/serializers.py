"""DRF serializers for Originality & Code Similarity Reports."""

from decimal import Decimal

from rest_framework import serializers

from apps.similarity.models import SimilarityReport


class SimilarityReportSerializer(serializers.ModelSerializer):
    filename = serializers.CharField(source="deliverable_version.original_filename", read_only=True)
    version_number = serializers.IntegerField(
        source="deliverable_version.version_number", read_only=True
    )
    team_name = serializers.CharField(
        source="deliverable_version.deliverable.milestone.allocation.team.name",
        read_only=True,
    )

    class Meta:
        model = SimilarityReport
        fields = [
            "id",
            "deliverable_version",
            "filename",
            "version_number",
            "team_name",
            "tool_used",
            "status",
            "similarity_score",
            "threshold_used",
            "matched_sources",
            "is_flagged",
            "error_message",
            "checked_at",
            "reviewed_by",
            "review_status",
            "review_notes",
            "created_at",
        ]
        read_only_fields = fields


class QueueSimilarityCheckSerializer(serializers.Serializer):
    deliverable_version_id = serializers.UUIDField()
    threshold = serializers.DecimalField(
        max_digits=5,
        decimal_places=2,
        required=False,
        min_value=Decimal("0.00"),
        max_value=Decimal("100.00"),
    )


class ReviewSimilaritySerializer(serializers.Serializer):
    decision = serializers.ChoiceField(
        choices=[
            SimilarityReport.ReviewStatus.CLEARED,
            SimilarityReport.ReviewStatus.CONFIRMED_PLAGIARISM,
        ]
    )
    notes = serializers.CharField(required=False, allow_blank=True, default="")
