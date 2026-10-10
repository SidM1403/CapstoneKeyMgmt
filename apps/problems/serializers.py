"""DRF serializers for Problem Statements."""

from rest_framework import serializers

from apps.problems.models import ProblemStatement


class ProblemStatementSerializer(serializers.ModelSerializer):
    class Meta:
        model = ProblemStatement
        fields = [
            "id",
            "title",
            "description",
            "department",
            "tags",
            "required_skills",
            "min_team_size",
            "max_team_size",
            "academic_year",
            "is_sponsored",
            "sponsor",
            "status",
            "curator_notes",
            "published_at",
            "created_at",
        ]
        read_only_fields = [
            "id",
            "sponsor",
            "status",
            "curator_notes",
            "published_at",
            "created_at",
        ]

    def validate(self, attrs):
        min_size = attrs.get("min_team_size", getattr(self.instance, "min_team_size", 2))
        max_size = attrs.get("max_team_size", getattr(self.instance, "max_team_size", 5))
        if min_size > max_size:
            raise serializers.ValidationError("min_team_size cannot exceed max_team_size.")
        return attrs
