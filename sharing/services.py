import hashlib
import secrets
from datetime import timedelta

from django.conf import settings
from django.db import transaction
from django.db.models import F
from django.utils import timezone

from accounts import policies
from audit.services import record
from common.errors import Conflict, NotFound
from orders import services as order_services
from orders.models import OrderStatus as S
from reporting.models import Report

from .models import ShareLink


def hash_token(raw):
    return hashlib.sha256(raw.encode()).hexdigest()


@transaction.atomic
def create_share_link(*, actor, order_id, ttl_days=None):
    """Returns (link, raw_token). The raw token is never stored; show it once."""
    order = order_services.lock_order(order_id)
    policies.check(policies.can_share_report, actor, order)
    if order.status not in (S.SIGNED, S.AMENDING, S.AMENDED):
        raise Conflict("Only orders with a signed report can be shared.", code="not_signed")
    raw = secrets.token_urlsafe(32)
    link = ShareLink.objects.create(
        order=order, token_hash=hash_token(raw), created_by=actor if actor and actor.pk else None,
        expires_at=timezone.now() + timedelta(days=ttl_days or settings.SHARE_LINK_TTL_DAYS),
    )
    record(actor, "share_link.created", link, order=order, expires_at=link.expires_at.isoformat())
    return link, raw


@transaction.atomic
def revoke_share_link(*, actor, link_id):
    try:
        link = ShareLink.objects.select_for_update().select_related("order").get(pk=link_id)
    except ShareLink.DoesNotExist:
        raise NotFound("Share link not found.")
    policies.check(policies.can_share_report, actor, link.order)
    if link.revoked_at is None:
        link.revoked_at = timezone.now()
        link.save(update_fields=["revoked_at"])
        record(actor, "share_link.revoked", link, order=link.order)
    return link


def resolve_and_record_access(raw_token):
    """
    Look up a token for the patient portal. Invalid, expired and revoked all
    raise the same NotFound so the endpoint reveals nothing.
    Returns (order, latest signed ReportVersion).
    """
    now = timezone.now()
    with transaction.atomic():
        link = (
            ShareLink.objects.select_related("order__patient", "order__procedure")
            .filter(token_hash=hash_token(raw_token), revoked_at__isnull=True, expires_at__gt=now)
            .first()
        )
        if link is None:
            raise NotFound("Link not found.")
        report = Report.objects.filter(order=link.order).first()
        version = report.latest_signed_version() if report else None
        if version is None:
            raise NotFound("Link not found.")
        ShareLink.objects.filter(pk=link.pk).update(access_count=F("access_count") + 1, last_accessed_at=now)
        record(None, "share_link.accessed", link, order=link.order, version=version.number)
    return link.order, version
