"""DRF serializers for Team Formation."""

from rest_framework import serializers

from apps.teams.models import Team, TeamInvitation, TeamMember


class TeamMemberSerializer(serializers.ModelSerializer):
    username = serializers.CharField(source="student.username", read_only=True)
    full_name = serializers.SerializerMethodField()
    department = serializers.CharField(source="student.department", read_only=True)

    class Meta:
        model = TeamMember
        fields = ["id", "student", "username", "full_name", "department", "role_in_team"]
        read_only_fields = fields

    def get_full_name(self, obj: TeamMember) -> str:
        return obj.student.get_full_name() or obj.student.username


class TeamSerializer(serializers.ModelSerializer):
    members = serializers.SerializerMethodField()

    class Meta:
        model = Team
        fields = [
            "id",
            "name",
            "academic_year",
            "leader",
            "status",
            "is_cross_department",
            "locked_at",
            "members",
            "created_at",
        ]
        read_only_fields = [
            "id",
            "leader",
            "status",
            "is_cross_department",
            "locked_at",
            "members",
            "created_at",
        ]

    def get_members(self, obj: Team) -> list[dict]:
        active = obj.memberships.filter(is_active=True).select_related("student")
        return TeamMemberSerializer(active, many=True).data


class TeamInviteRequestSerializer(serializers.Serializer):
    invitee_id = serializers.UUIDField()


class TeamInvitationSerializer(serializers.ModelSerializer):
    team_name = serializers.CharField(source="team.name", read_only=True)

    class Meta:
        model = TeamInvitation
        fields = ["id", "team", "team_name", "invited_by", "invitee", "status", "created_at"]
        read_only_fields = fields


class InvitationRespondSerializer(serializers.Serializer):
    action = serializers.ChoiceField(choices=["accept", "decline"])


class RemoveMemberSerializer(serializers.Serializer):
    student_id = serializers.UUIDField()
