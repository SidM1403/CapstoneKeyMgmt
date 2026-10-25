"""DRF serializers for Milestones, Deliverables, and Immutable Versions."""

from rest_framework import serializers

from apps.milestones.models import Deliverable, DeliverableVersion, Milestone, MilestoneTemplate


class DeliverableVersionSerializer(serializers.ModelSerializer):
    submitted_by_username = serializers.CharField(source="submitted_by.username", read_only=True)

    class Meta:
        model = DeliverableVersion
        fields = [
            "id",
            "deliverable",
            "submitted_by",
            "submitted_by_username",
            "original_filename",
            "file_size",
            "mime_type",
            "version_number",
            "submitted_at",
            "checksum",
        ]
        read_only_fields = fields


class DeliverableSerializer(serializers.ModelSerializer):
    versions = DeliverableVersionSerializer(many=True, read_only=True)

    class Meta:
        model = Deliverable
        fields = [
            "id",
            "milestone",
            "title",
            "description",
            "deliverable_type",
            "versions",
            "created_at",
        ]
        read_only_fields = fields


class DeliverableUploadSerializer(serializers.Serializer):
    """Strictly validates only the uploaded file; version_number/submitted_at are server-only."""

    file = serializers.FileField()


class MilestoneSerializer(serializers.ModelSerializer):
    team_name = serializers.CharField(source="allocation.team.name", read_only=True)
    deliverables = DeliverableSerializer(many=True, read_only=True)

    class Meta:
        model = Milestone
        fields = [
            "id",
            "allocation",
            "team_name",
            "title",
            "description",
            "due_date",
            "completed_at",
            "status",
            "deliverables",
            "created_at",
        ]
        read_only_fields = [
            "id",
            "team_name",
            "completed_at",
            "status",
            "deliverables",
            "created_at",
        ]


class ApplyTemplateSerializer(serializers.Serializer):
    allocation_id = serializers.UUIDField()
    template_id = serializers.UUIDField()
    start_date = serializers.DateField()


class MilestoneCreateSerializer(serializers.Serializer):
    allocation_id = serializers.UUIDField()
    title = serializers.CharField(max_length=200)
    description = serializers.CharField(required=False, allow_blank=True, default="")
    due_date = serializers.DateField()
    deliverable_title = serializers.CharField(max_length=200, required=False, allow_blank=True)
    deliverable_type = serializers.ChoiceField(
        choices=Deliverable.DeliverableType.choices,
        default=Deliverable.DeliverableType.DOCUMENT,
    )


class MilestoneTemplateSerializer(serializers.ModelSerializer):
    class Meta:
        model = MilestoneTemplate
        fields = ["id", "name", "programme", "milestones_json", "is_active"]
        read_only_fields = fields
