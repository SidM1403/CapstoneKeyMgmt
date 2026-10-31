"""DRF serializers for Supervision Meeting Logs and Project Repository Links."""

from rest_framework import serializers

from apps.supervision.models import MeetingLog, ProjectRepositoryLink


class MeetingLogSerializer(serializers.ModelSerializer):
    class Meta:
        model = MeetingLog
        fields = [
            "id",
            "allocation",
            "created_by",
            "scheduled_at",
            "actual_date",
            "agenda",
            "notes",
            "supervisor_feedback",
            "action_items",
            "status",
            "created_at",
        ]
        read_only_fields = fields


class MeetingScheduleRequestSerializer(serializers.Serializer):
    allocation_id = serializers.UUIDField()
    scheduled_at = serializers.DateTimeField()
    agenda = serializers.CharField()
    attendee_ids = serializers.ListField(
        child=serializers.UUIDField(), required=False, default=list
    )


class MeetingNotesRequestSerializer(serializers.Serializer):
    notes = serializers.CharField()
    action_items = serializers.ListField(
        child=serializers.CharField(), required=False, default=list
    )
    actual_date = serializers.DateTimeField(required=False, allow_null=True)
    status = serializers.ChoiceField(
        choices=MeetingLog.Status.choices,
        default=MeetingLog.Status.COMPLETED,
    )


class SupervisorFeedbackRequestSerializer(serializers.Serializer):
    feedback = serializers.CharField()


class ProjectRepositoryLinkSerializer(serializers.ModelSerializer):
    class Meta:
        model = ProjectRepositoryLink
        fields = [
            "id",
            "allocation",
            "provider",
            "repo_url",
            "sync_status",
            "sync_error",
            "last_synced_at",
            "commit_summary",
            "created_at",
        ]
        read_only_fields = fields


class RepositoryLinkRequestSerializer(serializers.Serializer):
    allocation_id = serializers.UUIDField()
    provider = serializers.ChoiceField(
        choices=ProjectRepositoryLink.Provider.choices,
        default=ProjectRepositoryLink.Provider.GITHUB,
    )
    repo_url = serializers.URLField()
    access_token = serializers.CharField(required=False, allow_blank=True, default="")
