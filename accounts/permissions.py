from rest_framework.permissions import BasePermission

from .models import Role


class RolePermission(BasePermission):
    """
    Views declare `role_map = {key: (roles...)}`. Lookup order for a request:
    "<action>.<method>", "<action>", "*". `action` is the viewset action, or
    the lowercase HTTP method for plain APIViews. No match -> admin only.
    """

    def has_permission(self, request, view):
        user = request.user
        if not (user and user.is_authenticated):
            return False
        method = request.method.lower()
        action = getattr(view, "action", None) or method
        role_map = getattr(view, "role_map", {})
        for key in (f"{action}.{method}", action, "*"):
            if key in role_map:
                return user.role in role_map[key]
        return user.role == Role.ADMIN
