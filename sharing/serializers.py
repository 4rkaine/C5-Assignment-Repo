from rest_framework import serializers

from .models import ShareLink


class ShareLinkSerializer(serializers.ModelSerializer):
    """Never exposes the token hash."""

    class Meta:
        model = ShareLink
        fields = ["id", "order", "access_method", "created_by", "expires_at", "revoked_at",
                  "access_count", "last_accessed_at", "created_at"]


class ShareLinkCreateSerializer(serializers.Serializer):
    ttl_days = serializers.IntegerField(required=False, min_value=1, max_value=90)
