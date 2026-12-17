from rest_framework import serializers

from .models import Report, ReportVersion


class ReportVersionSerializer(serializers.ModelSerializer):
    class Meta:
        model = ReportVersion
        fields = ["id", "number", "status", "sections", "amendment_reason", "created_by",
                  "signed_by", "signed_at", "content_hash", "created_at"]


class ReportSerializer(serializers.ModelSerializer):
    versions = ReportVersionSerializer(many=True, read_only=True)

    class Meta:
        model = Report
        fields = ["id", "order", "template_version", "archived_at", "created_at", "versions"]


class DraftSerializer(serializers.Serializer):
    sections = serializers.DictField(child=serializers.CharField(allow_blank=True))
    template_version = serializers.IntegerField(required=False)


class AmendSerializer(serializers.Serializer):
    reason = serializers.CharField()
