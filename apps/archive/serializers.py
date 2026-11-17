"""DRF Serializers for Institutional Archive & Public Showcase (zero evaluation exposure)."""

from rest_framework import serializers

from apps.archive.models import ArchiveEntry


class ArchiveEntrySerializer(serializers.ModelSerializer):
    problem_title = serializers.CharField(
        source="allocation.problem_statement.title", read_only=True
    )
    team_name = serializers.CharField(source="allocation.team.name", read_only=True)
    department = serializers.CharField(
        source="allocation.problem_statement.department", read_only=True
    )
    academic_year = serializers.CharField(source="allocation.academic_year", read_only=True)
    is_public = serializers.BooleanField(
        source="showcase_permission.is_public", read_only=True, default=False
    )
    restricted_fields = serializers.JSONField(
        source="showcase_permission.restricted_fields", read_only=True, default=list
    )

    class Meta:
        model = ArchiveEntry
        fields = [
            "id",
            "allocation",
            "problem_title",
            "team_name",
            "department",
            "academic_year",
            "abstract",
            "keywords",
            "repository_url",
            "outcomes",
            "is_public",
            "restricted_fields",
            "archived_at",
        ]
        read_only_fields = [
            "id",
            "problem_title",
            "team_name",
            "department",
            "academic_year",
            "is_public",
            "restricted_fields",
            "archived_at",
        ]


class ArchiveCreateInputSerializer(serializers.Serializer):
    allocation_id = serializers.UUIDField()
    abstract = serializers.CharField()
    keywords = serializers.ListField(child=serializers.CharField(), required=False, default=list)
    repository_url = serializers.URLField(required=False, allow_blank=True, default="")
    outcomes = serializers.ListField(child=serializers.DictField(), required=False, default=list)


class ShowcasePermissionInputSerializer(serializers.Serializer):
    is_public = serializers.BooleanField()
    restricted_fields = serializers.ListField(
        child=serializers.CharField(), required=False, default=list
    )


class PublicShowcaseItemSerializer(serializers.Serializer):
    id = serializers.UUIDField()
    problem_title = serializers.CharField()
    team_name = serializers.CharField()
    department = serializers.CharField()
    academic_year = serializers.CharField()
    abstract = serializers.CharField()
    keywords = serializers.ListField(child=serializers.CharField())
    sponsor_name = serializers.CharField(allow_null=True)
    repository_url = serializers.CharField(allow_blank=True)
    final_report_url = serializers.CharField(allow_null=True)
    final_report_available = serializers.BooleanField()
    outcomes = serializers.ListField(child=serializers.DictField())
    archived_at = serializers.DateTimeField(allow_null=True)
