from rest_framework import serializers

from .models import Patient


class PatientSerializer(serializers.ModelSerializer):
    class Meta:
        model = Patient
        fields = ["id", "mrn", "first_name", "last_name", "date_of_birth", "sex", "phone", "email", "created_at", "updated_at"]
        read_only_fields = ["created_at", "updated_at"]

    def validate_mrn(self, value):
        value = value.strip().upper()  # stored uppercase; check uniqueness on that form
        qs = Patient.objects.filter(mrn=value)
        if self.instance is not None:
            qs = qs.exclude(pk=self.instance.pk)
        if qs.exists():
            raise serializers.ValidationError("A patient with this MRN already exists.")
        return value
