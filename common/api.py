from rest_framework.response import Response
from rest_framework.views import exception_handler as drf_handler

from common.errors import DomainError


def exception_handler(exc, context):
    if isinstance(exc, DomainError):
        return Response({"code": exc.code, "detail": exc.message}, status=exc.status_code)
    return drf_handler(exc, context)


def get_actor(request):
    """The authenticated user performing the action."""
    return request.user
