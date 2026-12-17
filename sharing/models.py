from django.conf import settings
from django.db import models


class ShareLink(models.Model):
    """
    Patient access to an order's latest signed report. Lives in its own table:
    it is read ~once per order, so it must not add weight to order lookups.
    Only a SHA-256 hash of the token is stored; the raw token is shown once.
    """

    class Method(models.TextChoices):
        MAGIC_LINK = "magic_link", "Magic link"
        OTP = "otp", "One-time code"  # reserved for later

    order = models.ForeignKey("orders.Order", on_delete=models.CASCADE, related_name="share_links")
    token_hash = models.CharField(max_length=64, unique=True)
    access_method = models.CharField(max_length=12, choices=Method.choices, default=Method.MAGIC_LINK)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    expires_at = models.DateTimeField()
    revoked_at = models.DateTimeField(null=True, blank=True)
    access_count = models.PositiveIntegerField(default=0)
    last_accessed_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        indexes = [models.Index(fields=["order", "-created_at"])]
