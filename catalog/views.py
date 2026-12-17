from django.db import transaction
from django.db.models import Max
from rest_framework import viewsets
from rest_framework.decorators import action
from rest_framework.response import Response

from accounts import policies
from common.api import get_actor

from .models import Procedure, ReportTemplate, ReportTemplateVersion
from .serializers import ProcedureSerializer, ReportTemplateSerializer, ReportTemplateVersionSerializer


class ProcedureViewSet(viewsets.ModelViewSet):
    role_map = {"list": policies.ALL_ROLES, "retrieve": policies.ALL_ROLES, "*": (policies.ADMIN,)}
    serializer_class = ProcedureSerializer

    def get_queryset(self):
        qs = Procedure.objects.all()
        p = self.request.query_params
        if p.get("modality"):
            qs = qs.filter(modality=p["modality"])
        if p.get("active") in ("1", "true"):
            qs = qs.filter(is_active=True)
        return qs


class ReportTemplateViewSet(viewsets.ModelViewSet):
    role_map = {"list": policies.ALL_ROLES, "retrieve": policies.ALL_ROLES,
                "versions.get": policies.ALL_ROLES, "*": (policies.ADMIN,)}
    queryset = ReportTemplate.objects.all()
    serializer_class = ReportTemplateSerializer

    @action(detail=True, methods=["get", "post"], serializer_class=ReportTemplateVersionSerializer)
    def versions(self, request, pk=None):
        """GET: list versions. POST {"sections": [...]}: publish a new immutable version."""
        template = self.get_object()
        if request.method == "GET":
            return Response(ReportTemplateVersionSerializer(template.versions.order_by("-version"), many=True).data)
        s = ReportTemplateVersionSerializer(data=request.data)
        s.is_valid(raise_exception=True)
        with transaction.atomic():
            ReportTemplate.objects.select_for_update().get(pk=template.pk)
            nxt = (template.versions.aggregate(m=Max("version"))["m"] or 0) + 1
            actor = get_actor(request)
            v = ReportTemplateVersion.objects.create(
                template=template, version=nxt, sections=s.validated_data["sections"],
                created_by=actor if actor and actor.pk else None,
            )
        return Response(ReportTemplateVersionSerializer(v).data, status=201)
