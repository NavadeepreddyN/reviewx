from rest_framework import serializers
from .models import Notification


class NotificationSerializer(serializers.ModelSerializer):
    class Meta:
        model = Notification
        fields = [
            "id",
            "event_type",
            "title",
            "body",
            "entity_type",
            "entity_id",
            "action_url",
            "is_read",
            "read_at",
            "created_at",
        ]
