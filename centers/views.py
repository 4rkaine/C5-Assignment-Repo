from rest_framework import mixins, viewsets

from accounts import policies
from accounts.models import Role

from .models import Center
from .serializers import CenterSerializer


class CenterViewSet(mixins.ListModelMixin, mixins.RetrieveModelMixin, viewsets.GenericViewSet):
    """The centers you work at (every center for a platform admin)."""
    serializer_class = CenterSerializer
    pagination_class = None
    role_map = {"list": policies.ALL_ROLES, "retrieve": policies.ALL_ROLES}

    def get_queryset(self):
        u = self.request.user
        return Center.objects.all() if u.role == Role.ADMIN else u.centers.all()
