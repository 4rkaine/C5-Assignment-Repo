from rest_framework import mixins, viewsets

from accounts import policies

from .models import AuditEvent
from .serializers import AuditEventSerializer


class AuditEventViewSet(mixins.ListModelMixin, mixins.RetrieveModelMixin, viewsets.GenericViewSet):
    serializer_class = AuditEventSerializer
    role_map = {"*": (policies.ADMIN,)}

    def get_queryset(self):
        qs = AuditEvent.objects.all()
        p = self.request.query_params
        if p.get("order"):
            qs = qs.filter(order_id=p["order"])
        if p.get("action"):
            qs = qs.filter(action=p["action"])
        if p.get("actor"):
            qs = qs.filter(actor_id=p["actor"])
        return qs
