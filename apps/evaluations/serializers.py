"""DRF Serializers for Rubrics, Viva Schedules, Evaluations, and Moderation."""

from rest_framework import serializers

from apps.evaluations.models import Evaluation, Moderation, Rubric, VivaSchedule


class RubricSerializer(serializers.ModelSerializer):
    class Meta:
        model = Rubric
        fields = [
            "id",
            "name",
            "programme",
            "criteria",
            "total_max_score",
            "divergence_threshold_pct",
            "is_active",
            "created_at",
        ]
        read_only_fields = ["id", "total_max_score", "created_at"]


class VivaScheduleSerializer(serializers.ModelSerializer):
    examiner_ids = serializers.ListField(
        child=serializers.UUIDField(),
        write_only=True,
        required=True,
    )
    team_name = serializers.CharField(source="allocation.team.name", read_only=True)
    problem_title = serializers.CharField(
        source="allocation.problem_statement.title", read_only=True
    )

    class Meta:
        model = VivaSchedule
        fields = [
            "id",
            "allocation",
            "team_name",
            "problem_title",
            "scheduled_at",
            "venue",
            "status",
            "notes",
            "examiner_ids",
            "created_at",
        ]
        read_only_fields = ["id", "status", "created_at", "team_name", "problem_title"]


class EvaluationSerializer(serializers.ModelSerializer):
    class Meta:
        model = Evaluation
        fields = [
            "id",
            "allocation",
            "examiner",
            "rubric",
            "scores",
            "total_score",
            "comments",
            "is_final",
            "evaluated_at",
        ]
        read_only_fields = ["id", "examiner", "total_score", "evaluated_at"]


class EvaluationSubmitInputSerializer(serializers.Serializer):
    allocation_id = serializers.UUIDField()
    rubric_id = serializers.UUIDField()
    scores = serializers.DictField(child=serializers.CharField())
    comments = serializers.CharField(required=False, allow_blank=True, default="")
    is_final = serializers.BooleanField(required=False, default=True)


class ModerationSerializer(serializers.ModelSerializer):
    team_name = serializers.CharField(source="allocation.team.name", read_only=True)
    rubric_name = serializers.CharField(source="rubric.name", read_only=True)

    class Meta:
        model = Moderation
        fields = [
            "id",
            "allocation",
            "team_name",
            "rubric",
            "rubric_name",
            "triggered_by_rule",
            "divergence_percentage",
            "moderator",
            "moderated_score",
            "resolution",
            "resolved_at",
            "status",
        ]


class ModerationResolveInputSerializer(serializers.Serializer):
    moderated_score = serializers.DecimalField(max_digits=6, decimal_places=2)
    resolution = serializers.CharField()
