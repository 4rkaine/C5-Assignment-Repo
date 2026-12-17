"""What a patient is allowed to know about an order: processing or ready, and an ETA."""
import math
from datetime import timedelta

from django.conf import settings
from django.utils import timezone

from orders.models import OrderStatus as S
from reporting.models import Report

READY = (S.SIGNED, S.AMENDING, S.AMENDED)  # a signed version exists (amending keeps the signed one visible)


def turnaround(order):
    hours = {"stat": settings.PORTAL_TURNAROUND_STAT_HOURS, "urgent": settings.PORTAL_TURNAROUND_URGENT_HOURS}
    return timedelta(hours=hours.get(order.priority, settings.PORTAL_TURNAROUND_ROUTINE_HOURS))


def estimated_ready_at(order):
    """Booking time (or the scan time, if later) plus the priority's turnaround, rounded up to the hour."""
    base = max(order.created_at, order.scheduled_at) if order.scheduled_at else order.created_at
    eta = base + turnaround(order)
    return eta.replace(minute=0, second=0, microsecond=0) + timedelta(hours=1) if (eta.minute or eta.second) else eta


def patient_view(order):
    """Returns a dict safe to show to the patient. Never includes clinical or internal fields."""
    if order.status == S.CANCELLED:
        return {"state": "cancelled", "step": 0}
    if order.status in READY:
        report = Report.objects.filter(order=order).first()
        version = report.latest_signed_version() if report else None
        if version:
            return {"state": "ready", "step": 3, "version": version}
    eta = estimated_ready_at(order)
    return {
        "state": "processing",
        "step": 1 if order.status == S.ORDERED else 2,
        "eta": eta,
        "overdue": timezone.now() > eta,
        "scan_pending": bool(order.scheduled_at and order.scheduled_at > timezone.now()),
    }
