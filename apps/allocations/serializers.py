"""DRF serializers for Team Preferences and Fair Allocation Engine."""

from rest_framework import serializers

from apps.allocations.models import ProjectAllocation, TeamPreference


class TeamPreferenceSerializer(serializers.ModelSerializer):
    problem_title = serializers.CharField(source="problem_statement.title", read_only=True)

    class Meta:
        model = TeamPreference
        fields = ["id", "team", "problem_statement", "problem_title", "rank", "submitted_at"]
        read_only_fields = fields


class PreferenceSubmitSerializer(serializers.Serializer):
    team_id = serializers.UUIDField()
    problem_ids = serializers.ListField(
        child=serializers.UUIDField(),
        allow_empty=False,
    )


class ProjectAllocationSerializer(serializers.ModelSerializer):
    team_name = serializers.CharField(source="team.name", read_only=True)
    problem_title = serializers.CharField(source="problem_statement.title", read_only=True)
    supervisor_name = serializers.SerializerMethodField()

    class Meta:
        model = ProjectAllocation
        fields = [
            "id",
            "team",
            "team_name",
            "problem_statement",
            "problem_title",
            "supervisor",
            "supervisor_name",
            "academic_year",
            "allocation_method",
            "match_score",
            "status",
            "notes",
            "allocated_at",
        ]
        read_only_fields = fields

    def get_supervisor_name(self, obj: ProjectAllocation) -> str | None:
        if obj.supervisor is None:
            return None
        return obj.supervisor.get_full_name() or obj.supervisor.username


class RunAllocationRequestSerializer(serializers.Serializer):
    academic_year = serializers.CharField(max_length=9)
    dry_run = serializers.BooleanField(default=True)
    allow_unranked_fallback = serializers.BooleanField(default=True)


class AdjustAllocationRequestSerializer(serializers.Serializer):
    new_problem_id = serializers.UUIDField(required=False, allow_null=True)
    new_supervisor_id = serializers.UUIDField(required=False, allow_null=True)
    notes = serializers.CharField(required=False, allow_blank=True, default="")
