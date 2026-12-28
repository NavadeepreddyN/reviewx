from rest_framework import serializers
from apps.accounts.serializers import UserSerializer
from .models import Organization, OrganizationInvitation, OrganizationMember


class OrganizationSerializer(serializers.ModelSerializer):
    member_count = serializers.IntegerField(read_only=True, default=0)
    my_role = serializers.CharField(read_only=True, default="")

    class Meta:
        model = Organization
        fields = [
            "id",
            "name",
            "slug",
            "description",
            "settings",
            "member_count",
            "my_role",
            "created_at",
            "updated_at",
        ]
        read_only_fields = ["id", "slug", "member_count", "my_role", "created_at", "updated_at"]


class OrganizationCreateSerializer(serializers.Serializer):
    name = serializers.CharField(max_length=120, min_length=2)
    description = serializers.CharField(max_length=500, required=False, allow_blank=True, default="")


class OrganizationMemberSerializer(serializers.ModelSerializer):
    user = UserSerializer(read_only=True)

    class Meta:
        model = OrganizationMember
        fields = ["id", "user", "role", "joined_at"]
        read_only_fields = ["id", "user", "joined_at"]


class MemberRoleUpdateSerializer(serializers.Serializer):
    role = serializers.ChoiceField(choices=OrganizationMember.ROLE_CHOICES)


class OrganizationInvitationSerializer(serializers.ModelSerializer):
    invited_by_email = serializers.EmailField(source="invited_by.email", read_only=True, default="")

    class Meta:
        model = OrganizationInvitation
        fields = [
            "id",
            "email",
            "role",
            "status",
            "invited_by_email",
            "expires_at",
            "accepted_at",
            "created_at",
        ]
        read_only_fields = ["id", "status", "invited_by_email", "expires_at", "accepted_at", "created_at"]


class InvitationCreateSerializer(serializers.Serializer):
    email = serializers.EmailField(max_length=255)
    role = serializers.ChoiceField(choices=OrganizationMember.ROLE_CHOICES, default=OrganizationMember.ROLE_DEVELOPER)


class InvitationAcceptSerializer(serializers.Serializer):
    token = serializers.CharField(min_length=20)
