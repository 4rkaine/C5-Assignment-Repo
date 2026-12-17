from django.shortcuts import get_object_or_404
from rest_framework.response import Response
from rest_framework.views import APIView

from accounts import policies
from catalog.models import ReportTemplateVersion
from common.api import get_actor
from common.errors import NotFound

from . import services
from .models import Report
from .serializers import AmendSerializer, DraftSerializer, ReportSerializer, ReportVersionSerializer


def _report_for(actor, order_id):
    services.require_view(actor, order_id)
    report = Report.objects.prefetch_related("versions").filter(order_id=order_id).first()
    if report is None:
        raise NotFound("No report for this order yet.")
    return report


class ReportView(APIView):
    role_map = {"*": (policies.STAFF, policies.ADMIN, policies.RADIOLOGIST)}
    """GET the report with all versions."""
    serializer_class = ReportSerializer

    def get(self, request, order_id):
        return Response(ReportSerializer(_report_for(request.user, order_id)).data)


class DraftView(APIView):
    role_map = {"*": (policies.RADIOLOGIST,)}
    """PUT/PATCH: create or update the current draft."""
    serializer_class = DraftSerializer

    def put(self, request, order_id):
        s = DraftSerializer(data=request.data)
        s.is_valid(raise_exception=True)
        tv = None
        if "template_version" in s.validated_data:
            tv = get_object_or_404(ReportTemplateVersion, pk=s.validated_data["template_version"])
        v = services.save_draft(actor=get_actor(request), order_id=order_id,
                                sections=s.validated_data["sections"], template_version=tv)
        return Response(ReportVersionSerializer(v).data)

    patch = put


class SignView(APIView):
    role_map = {"*": (policies.RADIOLOGIST,)}
    serializer_class = ReportVersionSerializer

    def post(self, request, order_id):
        v = services.sign(actor=get_actor(request), order_id=order_id)
        return Response(ReportVersionSerializer(v).data)


class AmendView(APIView):
    role_map = {"*": (policies.RADIOLOGIST,)}
    serializer_class = AmendSerializer

    def post(self, request, order_id):
        s = AmendSerializer(data=request.data)
        s.is_valid(raise_exception=True)
        v = services.amend(actor=get_actor(request), order_id=order_id, reason=s.validated_data["reason"])
        return Response(ReportVersionSerializer(v).data, status=201)


class VersionListView(APIView):
    role_map = {"*": (policies.STAFF, policies.ADMIN, policies.RADIOLOGIST)}
    serializer_class = ReportVersionSerializer

    def get(self, request, order_id):
        return Response(ReportVersionSerializer(_report_for(request.user, order_id).versions.all(), many=True).data)
