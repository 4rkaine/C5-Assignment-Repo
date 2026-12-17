from django.conf import settings
from django.db import models

from common.errors import Conflict


class AuditEvent(models.Model):
    """Append-only log of who did what. Also serves as order status history."""
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    action = models.CharField(max_length=64, db_index=True)  # e.g. "order.assigned"
    object_type = models.CharField(max_length=64)
    object_id = models.CharField(max_length=64)
    order_id = models.BigIntegerField(null=True, blank=True)  # denormalised: no FK, so audit outlives data
    metadata = models.JSONField(default=dict, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        indexes = [
            models.Index(fields=["order_id", "created_at"]),
            models.Index(fields=["object_type", "object_id"]),
        ]

    def save(self, *args, **kwargs):
        if not self._state.adding:
            raise Conflict("Audit events are immutable.")
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise Conflict("Audit events cannot be deleted.")
