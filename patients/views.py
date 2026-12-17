from rest_framework import viewsets

from accounts import policies

from . import selectors
from .models import Patient
from .serializers import PatientSerializer


class PatientViewSet(viewsets.ModelViewSet):
    serializer_class = PatientSerializer
    role_map = {
        "list": policies.ALL_ROLES, "retrieve": policies.ALL_ROLES,
        "create": policies.OFFICE_ROLES, "partial_update": policies.OFFICE_ROLES,
        "update": policies.OFFICE_ROLES, "destroy": (policies.ADMIN,),
    }

    def get_queryset(self):
        qs = policies.visible_patients(self.request.user, Patient.objects.all())
        return selectors.search(qs, self.request.query_params.get("q"))
