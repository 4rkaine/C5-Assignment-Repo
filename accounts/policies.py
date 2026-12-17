"""
Authorization rules. Two kinds of gate:
  * action gating   -> by user role
  * data visibility -> by user id vs the order (a radiologist sees/acts only on
                       orders assigned to them)

Services call `check()` so the rules hold for every entry point (API, web
pages, Celery); DRF views additionally gate by role via RolePermission.
"""
from common.errors import PermissionDenied

from .models import Role

FRONT_DESK, STAFF, RADIOLOGIST, ADMIN = Role.FRONT_DESK, Role.STAFF, Role.RADIOLOGIST, Role.ADMIN
ALL_ROLES = (FRONT_DESK, STAFF, RADIOLOGIST, ADMIN)
OFFICE_ROLES = (FRONT_DESK, STAFF, ADMIN)   # non-clinical staff
MANAGER_ROLES = (STAFF, ADMIN)


def check(rule, *args):
    if not rule(*args):
        raise PermissionDenied(f"Not allowed: {rule.__name__}")


def _role(actor):
    return getattr(actor, "role", None) if actor is not None and getattr(actor, "is_authenticated", False) else None


def _centers(actor):
    """Centers the actor may act in; None means every center (platform admin)."""
    return None if _role(actor) == ADMIN else actor.center_ids


def _in_center(actor, center_id):
    c = _centers(actor)
    return c is None or center_id in c


def _assigned(actor, order):
    return _role(actor) == RADIOLOGIST and order.assigned_to_id == actor.pk and _in_center(actor, order.center_id)


# --- actions ---------------------------------------------------------------
def can_create_order(actor, center_id=None):
    """Role check; with a center, also that the actor works there."""
    return _role(actor) in (FRONT_DESK, ADMIN) and (center_id is None or _in_center(actor, center_id))


def can_update_order(actor, order):
    return _role(actor) in OFFICE_ROLES and _in_center(actor, order.center_id)


def can_assign_order(actor, order):
    return _role(actor) in MANAGER_ROLES and _in_center(actor, order.center_id)


def can_cancel_order(actor, order):
    return _role(actor) in OFFICE_ROLES and _in_center(actor, order.center_id)


def can_share_report(actor, order):
    return _role(actor) in MANAGER_ROLES and _in_center(actor, order.center_id)


def can_write_report(actor, order):
    return _assigned(actor, order)


can_sign_report = can_amend_report = can_write_report


# --- visibility ------------------------------------------------------------
def can_view_order(actor, order):
    r = _role(actor)
    return (r in OFFICE_ROLES and _in_center(actor, order.center_id)) or _assigned(actor, order)


def can_view_report(actor, order):
    r = _role(actor)
    return (r in MANAGER_ROLES and _in_center(actor, order.center_id)) or _assigned(actor, order)


def visible_orders(actor, qs):
    """Orders at the actor's centers; a radiologist further narrowed to their own assignments."""
    r = _role(actor)
    if r == ADMIN:
        return qs
    ids = actor.center_ids if r in OFFICE_ROLES or r == RADIOLOGIST else None
    if not ids:
        return qs.none()
    qs = qs.filter(center_id__in=ids)
    return qs.filter(assigned_to_id=actor.pk) if r == RADIOLOGIST else qs


def visible_patients(actor, qs):
    r = _role(actor)
    if r in OFFICE_ROLES:
        return qs
    if r == RADIOLOGIST:
        return qs.filter(orders__assigned_to_id=actor.pk).distinct()
    return qs.none()
