from django.conf import settings
from rest_framework import mixins, viewsets
from rest_framework.decorators import action
from rest_framework.response import Response

from accounts import policies
from audit.models import AuditEvent
from audit.serializers import AuditEventSerializer
from common.api import get_actor
from sharing import services as sharing_services
from sharing.models import ShareLink
from sharing.serializers import ShareLinkCreateSerializer, ShareLinkSerializer

from . import selectors, services
from .models import Order
from .serializers import (AssignSerializer, CancelSerializer, OrderCreateSerializer, OrderSerializer,
                          OrderUpdateSerializer)


class OrderViewSet(mixins.CreateModelMixin, mixins.ListModelMixin, mixins.RetrieveModelMixin,
                   mixins.UpdateModelMixin, viewsets.GenericViewSet):
    """
    The worklist. Query params for GET /orders/:
      status=ordered,assigned   assigned_to=<id>|unassigned   modality=CT
      priority=stat             q=<accession | MRN | patient name>
      created_after / created_before = ISO date(time)
    Without `status`, only active orders (ordered/assigned/reporting/amending) are listed; add scope=all for history.
    Keyset-paginated, newest first.
    """
    serializer_class = OrderSerializer
    http_method_names = ["get", "post", "patch", "head", "options"]

    role_map = {
        "list": policies.ALL_ROLES, "retrieve": policies.ALL_ROLES,
        "create": (policies.FRONT_DESK, policies.ADMIN),
        "partial_update": policies.OFFICE_ROLES, "cancel": policies.OFFICE_ROLES,
        "assign": policies.MANAGER_ROLES,
        "history": policies.ALL_ROLES,
        "share_links": policies.MANAGER_ROLES,
    }

    def get_queryset(self):
        # The active-first scope is for the list/search only; fetching one order by id works for any status.
        params = self.request.query_params if self.action == "list" else {"scope": "all"}
        return selectors.worklist(self.request.user, params)

    def create(self, request, *args, **kwargs):
        s = OrderCreateSerializer(data=request.data)
        s.is_valid(raise_exception=True)
        order = services.create_order(actor=get_actor(request), **s.validated_data)
        return Response(OrderSerializer(order).data, status=201)

    def partial_update(self, request, *args, **kwargs):
        s = OrderUpdateSerializer(data=request.data, partial=True)
        s.is_valid(raise_exception=True)
        order = services.update_order(actor=get_actor(request), order_id=kwargs["pk"], **s.validated_data)
        return Response(OrderSerializer(order).data)

    @action(detail=True, methods=["post"], serializer_class=AssignSerializer)
    def assign(self, request, pk=None):
        s = AssignSerializer(data=request.data)
        s.is_valid(raise_exception=True)
        order = services.assign_order(actor=get_actor(request), order_id=pk, radiologist_id=s.validated_data["radiologist"])
        return Response(OrderSerializer(order).data)

    @action(detail=True, methods=["post"], serializer_class=CancelSerializer)
    def cancel(self, request, pk=None):
        s = CancelSerializer(data=request.data)
        s.is_valid(raise_exception=True)
        order = services.cancel_order(actor=get_actor(request), order_id=pk, reason=s.validated_data.get("reason", ""))
        return Response(OrderSerializer(order).data)

    @action(detail=True, methods=["get"], serializer_class=AuditEventSerializer)
    def history(self, request, pk=None):
        events = AuditEvent.objects.filter(order_id=self.get_object().pk).order_by("created_at", "id")
        return Response(AuditEventSerializer(events, many=True).data)

    @action(detail=True, methods=["get", "post"], url_path="share-links", serializer_class=ShareLinkCreateSerializer)
    def share_links(self, request, pk=None):
        """POST creates a link; the response includes the one-time URL."""
        if request.method == "GET":
            links = ShareLink.objects.filter(order_id=self.get_object().pk).order_by("-created_at")
            return Response(ShareLinkSerializer(links, many=True).data)
        s = ShareLinkCreateSerializer(data=request.data)
        s.is_valid(raise_exception=True)
        link, raw = sharing_services.create_share_link(
            actor=get_actor(request), order_id=pk, ttl_days=s.validated_data.get("ttl_days"))
        data = ShareLinkSerializer(link).data
        data["url"] = f"{settings.PATIENT_PORTAL_BASE_URL.rstrip('/')}/r/{raw}/"  # shown once
        return Response(data, status=201)
