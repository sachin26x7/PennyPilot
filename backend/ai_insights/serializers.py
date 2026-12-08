from rest_framework import serializers

from .models import ChatMessage, ChatSession


class ChatMessageSerializer(serializers.ModelSerializer):
    class Meta:
        model = ChatMessage
        fields = ("id", "role", "content", "metadata", "created_at")
        read_only_fields = fields


class ChatSessionListSerializer(serializers.ModelSerializer):
    message_count = serializers.IntegerField(source="messages.count", read_only=True)

    class Meta:
        model = ChatSession
        fields = ("id", "title", "message_count", "created_at", "updated_at")
        read_only_fields = ("id", "message_count", "created_at", "updated_at")


class ChatSessionDetailSerializer(serializers.ModelSerializer):
    messages = ChatMessageSerializer(many=True, read_only=True)

    class Meta:
        model = ChatSession
        fields = ("id", "title", "messages", "created_at", "updated_at")
        read_only_fields = fields


class AIChatInputSerializer(serializers.Serializer):
    message = serializers.CharField(max_length=1200, trim_whitespace=True)
    session_id = serializers.IntegerField(min_value=1, required=False, allow_null=True)

    def validate_message(self, value):
        if not value.strip():
            raise serializers.ValidationError("Enter a question before sending.")
        return value.strip()
