"""
Patient portal login: email + one-time code (same temporary fixed code as staff
while settings.OTP_FIXED_CODE is set; nothing is emailed). Patients are
identified by the email on their record; no account is created.
"""
import logging
import secrets
from datetime import timedelta

from django.conf import settings
from django.db import transaction
from django.utils import timezone
from django.utils.crypto import constant_time_compare, salted_hmac

from patients.models import Patient

from .models import PatientOTP

log = logging.getLogger(__name__)
MAX_ATTEMPTS = 5
TTL = timedelta(minutes=10)


def _hash(email, code):
    return salted_hmac("portal.otp", f"{email}:{code}").hexdigest()


def _known(email):
    return bool(email) and Patient.objects.filter(email=email).exists()


def request_code(email):
    """Issue a code only for an email on file. Always returns None (no account oracle)."""
    email = (email or "").strip().lower()
    if not _known(email):
        return
    code = settings.OTP_FIXED_CODE or f"{secrets.randbelow(10**6):06d}"
    with transaction.atomic():
        PatientOTP.objects.filter(email=email, consumed_at__isnull=True).update(consumed_at=timezone.now())
        PatientOTP.objects.create(email=email, code_hash=_hash(email, code), expires_at=timezone.now() + TTL)
    log.info("Portal OTP delivery disabled; would email a login code to %s", email)  # stub


def verify_code(email, code):
    email = (email or "").strip().lower()
    with transaction.atomic():
        otp = (PatientOTP.objects.select_for_update()
               .filter(email=email, consumed_at__isnull=True, expires_at__gt=timezone.now())
               .order_by("-created_at").first())
        if otp is None or otp.attempts >= MAX_ATTEMPTS:
            return False
        otp.attempts += 1
        ok = constant_time_compare(otp.code_hash, _hash(email, (code or "").strip()))
        if ok:
            otp.consumed_at = timezone.now()
        otp.save(update_fields=["attempts", "consumed_at"])
    return ok
