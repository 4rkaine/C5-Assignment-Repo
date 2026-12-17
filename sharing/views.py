from django.http import Http404
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_GET
from rest_framework import mixins, viewsets
from rest_framework.decorators import action
from rest_framework.response import Response

from accounts import policies
from common.api import get_actor
from common.errors import NotFound
from portal import views as portal_views

from . import services
from .models import ShareLink
from .serializers import ShareLinkSerializer


class ShareLinkViewSet(mixins.ListModelMixin, mixins.RetrieveModelMixin, viewsets.GenericViewSet):
    queryset = ShareLink.objects.all()
    serializer_class = ShareLinkSerializer
    role_map = {"*": policies.MANAGER_ROLES}

    @action(detail=True, methods=["post"])
    def revoke(self, request, pk=None):
        link = services.revoke_share_link(actor=get_actor(request), link_id=pk)
        return Response(ShareLinkSerializer(link).data)


@never_cache
@require_GET
def shared_report(request, token):
    """Patient-facing page. Uniform 404 for any bad token; no indexing or referrer leakage."""
    try:
        order, version = services.resolve_and_record_access(token)
    except NotFound:
        raise Http404
    response = portal_views.render_shared(request, order, version)
    response["Referrer-Policy"] = "no-referrer"
    response["X-Robots-Tag"] = "noindex, nofollow"
    return response
