from rest_framework import serializers

from catalog.models import Procedure
from centers.models import Center
from patients.models import Patient

from .models import Order, PregnancyStatus, Priority


class OrderSerializer(serializers.ModelSerializer):
    patient_name = serializers.SerializerMethodField()
    patient_mrn = serializers.CharField(source="patient.mrn", read_only=True)
    procedure_name = serializers.CharField(source="procedure.name", read_only=True)
    center_name = serializers.CharField(source="center.name", read_only=True)
    modality = serializers.CharField(source="procedure.modality", read_only=True)

    class Meta:
        model = Order
        fields = [
            "id", "accession_number", "center", "center_name", "status", "priority", "patient", "patient_name", "patient_mrn",
            "procedure", "procedure_name", "modality", "clinical_indication", "pregnancy_status",
            "scheduled_at", "assigned_to", "created_by", "created_at", "updated_at",
        ]
        read_only_fields = ["accession_number", "center", "status", "assigned_to", "created_by", "created_at", "updated_at"]

    def get_patient_name(self, obj):
        return f"{obj.patient.last_name}, {obj.patient.first_name}"


class OrderCreateSerializer(serializers.Serializer):
    # Optional when the user works at exactly one center.
    center = serializers.PrimaryKeyRelatedField(queryset=Center.objects.filter(is_active=True), required=False)
    patient = serializers.PrimaryKeyRelatedField(queryset=Patient.objects.all())
    procedure = serializers.PrimaryKeyRelatedField(queryset=Procedure.objects.all())
    priority = serializers.ChoiceField(choices=Priority.choices, required=False)
    clinical_indication = serializers.CharField(required=False, allow_blank=True)
    pregnancy_status = serializers.ChoiceField(choices=PregnancyStatus.choices, required=False)
    scheduled_at = serializers.DateTimeField(required=False, allow_null=True)


class OrderUpdateSerializer(serializers.Serializer):
    priority = serializers.ChoiceField(choices=Priority.choices, required=False)
    clinical_indication = serializers.CharField(required=False, allow_blank=True)
    scheduled_at = serializers.DateTimeField(required=False, allow_null=True)


class AssignSerializer(serializers.Serializer):
    radiologist = serializers.IntegerField()


class CancelSerializer(serializers.Serializer):
    reason = serializers.CharField(required=False, allow_blank=True)
