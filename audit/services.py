from .models import AuditEvent


def record(actor, action, obj, order=None, **metadata):
    """Write an audit event. Call inside the same transaction as the change."""
    return AuditEvent.objects.create(
        actor=actor if actor is not None and getattr(actor, "pk", None) else None,
        action=action,
        object_type=obj.__class__.__name__,
        object_id=str(obj.pk),
        order_id=getattr(order, "pk", None),
        metadata=metadata,
    )
