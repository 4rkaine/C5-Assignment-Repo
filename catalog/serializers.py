from rest_framework import serializers

from .models import Procedure, ReportTemplate, ReportTemplateVersion


class ProcedureSerializer(serializers.ModelSerializer):
    class Meta:
        model = Procedure
        fields = ["id", "code", "name", "modality", "body_part", "requires_pregnancy_check", "requires_contrast",
                  "patient_instructions", "default_template", "is_active", "created_at"]
        read_only_fields = ["created_at"]


class ReportTemplateVersionSerializer(serializers.ModelSerializer):
    class Meta:
        model = ReportTemplateVersion
        fields = ["id", "template", "version", "sections", "created_by", "created_at"]
        read_only_fields = ["template", "version", "created_by", "created_at"]


class ReportTemplateSerializer(serializers.ModelSerializer):
    latest_version = serializers.SerializerMethodField()

    class Meta:
        model = ReportTemplate
        fields = ["id", "key", "name", "modality", "is_active", "latest_version", "created_at"]
        read_only_fields = ["created_at"]

    def get_latest_version(self, obj):
        v = obj.latest_version()
        return v.version if v else None
