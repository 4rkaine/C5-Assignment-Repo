"""
Email one-time-code login.

TEMPORARY: while settings.OTP_FIXED_CODE is set (default "9999") every code is
that value and nothing is emailed; `deliver()` only logs. To go live: unset
OTP_FIXED_CODE (random codes are then generated) and implement `deliver()`.
"""
import logging
import secrets
from datetime import timedelta

from django.conf import settings
from django.contrib.auth import get_user_model
from django.db import transaction
from django.utils import timezone
from django.utils.crypto import constant_time_compare, salted_hmac

from .models import LoginOTP

log = logging.getLogger(__name__)
MAX_ATTEMPTS = 5
TTL = timedelta(minutes=10)


def _hash(user_id, code):
    return salted_hmac("accounts.otp", f"{user_id}:{code}").hexdigest()


def deliver(user, code):
    # Stub: no email is sent. Replace with a real sender (via a Celery task).
    log.info("OTP delivery disabled; would email a login code to %s", user.email)


def request_code(email):
    """
    Issue a code if the email belongs to an active user. Always returns None so
    callers cannot tell whether an account exists.
    """
    user = get_user_model().objects.filter(email__iexact=(email or "").strip(), is_active=True).first()
    if user is None:
        return
    code = settings.OTP_FIXED_CODE or f"{secrets.randbelow(10**6):06d}"
    with transaction.atomic():
        LoginOTP.objects.filter(user=user, consumed_at__isnull=True).update(consumed_at=timezone.now())
        LoginOTP.objects.create(user=user, code_hash=_hash(user.pk, code), expires_at=timezone.now() + TTL)
    deliver(user, code)


def verify_code(email, code):
    """Return the user if the code is right, else None. Failed tries are counted."""
    user = get_user_model().objects.filter(email__iexact=(email or "").strip(), is_active=True).first()
    if user is None:
        return None
    with transaction.atomic():
        otp = (LoginOTP.objects.select_for_update()
               .filter(user=user, consumed_at__isnull=True, expires_at__gt=timezone.now())
               .order_by("-created_at").first())
        if otp is None or otp.attempts >= MAX_ATTEMPTS:
            return None
        otp.attempts += 1
        ok = constant_time_compare(otp.code_hash, _hash(user.pk, (code or "").strip()))
        if ok:
            otp.consumed_at = timezone.now()
        otp.save(update_fields=["attempts", "consumed_at"])
    return user if ok else None
