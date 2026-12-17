"""
Order business logic. Views stay thin; everything that changes state lives
here, runs in a transaction and writes an audit event.
"""
import uuid

from django.contrib.auth import get_user_model
from django.db import transaction

from accounts import policies
from audit.services import record
from common.errors import Conflict, DomainError, NotFound

from .models import Order, OrderStatus, PregnancyStatus

S = OrderStatus

# status -> statuses it may move to
TRANSITIONS = {
    S.ORDERED: {S.ASSIGNED, S.CANCELLED},
    S.ASSIGNED: {S.REPORTING, S.CANCELLED},
    S.REPORTING: {S.SIGNED, S.CANCELLED},
    S.SIGNED: {S.AMENDING},
    S.AMENDING: {S.AMENDED},
    S.AMENDED: {S.AMENDING},
    S.CANCELLED: set(),
}
REASSIGNABLE = {S.ORDERED, S.ASSIGNED, S.REPORTING}


def lock_order(order_id):
    try:
        return Order.objects.select_for_update().select_related("patient", "procedure", "center").get(pk=order_id)
    except Order.DoesNotExist:
        raise NotFound("Order not found.")


def transition(order, new_status, actor, **metadata):
    """Move an (already locked) order to a new status, enforcing the state machine."""
    if new_status not in TRANSITIONS[order.status]:
        raise Conflict(f"Cannot move order from '{order.status}' to '{new_status}'.", code="illegal_transition")
    old, order.status = order.status, new_status
    order.save(update_fields=["status", "updated_at"])
    record(actor, "order.status_changed", order, order=order, **{"from": old, "to": new_status}, **metadata)


@transaction.atomic
def _default_center(actor):
    """The one center the actor can book into, or ask them to choose."""
    from centers.models import Center
    qs = Center.objects.filter(is_active=True) if getattr(actor, "role", None) == "admin" else actor.centers.filter(is_active=True)
    found = list(qs[:2])
    if len(found) == 1:
        return found[0]
    raise DomainError("Choose an imaging center for this order.", code="center_required")


def create_order(*, actor, patient, procedure, center=None, **fields):
    policies.check(policies.can_create_order, actor)  # role first
    center = center or _default_center(actor)
    policies.check(policies.can_create_order, actor, center.pk)  # then: does the actor work at this center?
    if not center.is_active:
        raise DomainError("That imaging center is not active.", code="center_inactive")
    if not procedure.is_active:
        raise DomainError("Procedure is not active.", code="procedure_inactive")
    status = fields.get("pregnancy_status", PregnancyStatus.UNKNOWN)
    if (
        procedure.requires_pregnancy_check
        and patient.sex == patient.Sex.FEMALE
        and status == PregnancyStatus.UNKNOWN
    ):
        raise DomainError("Pregnancy status must be recorded for this procedure.", code="pregnancy_check_required")
    order = Order.objects.create(
        accession_number="ACC-" + uuid.uuid4().hex[:10].upper(),
        center=center,
        patient=patient,
        procedure=procedure,
        created_by=actor if actor and actor.pk else None,
        **fields,
    )
    record(actor, "order.created", order, order=order, procedure=procedure.code)
    return order


@transaction.atomic
def update_order(*, actor, order_id, **fields):
    order = lock_order(order_id)
    policies.check(policies.can_update_order, actor, order)
    if order.status in (S.CANCELLED, S.SIGNED, S.AMENDING, S.AMENDED):
        raise Conflict("Order can no longer be edited.", code="order_locked")
    for k, v in fields.items():
        setattr(order, k, v)
    order.save()
    record(actor, "order.updated", order, order=order, fields=sorted(fields))
    return order


@transaction.atomic
def assign_order(*, actor, order_id, radiologist_id):
    order = lock_order(order_id)
    policies.check(policies.can_assign_order, actor, order)
    User = get_user_model()
    try:
        radiologist = User.objects.get(pk=radiologist_id, role="radiologist", is_active=True)
    except User.DoesNotExist:
        raise DomainError("Assignee must be an active radiologist.", code="invalid_assignee")
    if not radiologist.centers.filter(pk=order.center_id).exists():
        raise DomainError("That radiologist does not work at this order's imaging center.", code="invalid_assignee")
    if order.status not in REASSIGNABLE:
        raise Conflict(f"Cannot assign an order that is '{order.status}'.", code="illegal_transition")
    previous = order.assigned_to_id
    order.assigned_to = radiologist
    order.save(update_fields=["assigned_to", "updated_at"])
    record(actor, "order.assigned", order, order=order, assigned_to=radiologist.pk, previous=previous)
    if order.status == S.ORDERED:
        transition(order, S.ASSIGNED, actor)
    return order


@transaction.atomic
def cancel_order(*, actor, order_id, reason=""):
    order = lock_order(order_id)
    policies.check(policies.can_cancel_order, actor, order)
    transition(order, S.CANCELLED, actor, reason=reason)
    return order
