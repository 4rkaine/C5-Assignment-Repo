from django.conf import settings
from django.db import models

from common.errors import Conflict


class Report(models.Model):
    """One report per order; its content lives in append-only ReportVersions."""
    order = models.OneToOneField("orders.Order", on_delete=models.PROTECT, related_name="report")
    template_version = models.ForeignKey("catalog.ReportTemplateVersion", null=True, blank=True, on_delete=models.PROTECT, related_name="+")
    # Set by the archive sweep; the actual cold-storage move comes with the file store.
    archived_at = models.DateTimeField(null=True, blank=True, db_index=True)
    created_at = models.DateTimeField(auto_now_add=True)

    def latest_version(self):
        return self.versions.order_by("-number").first()

    def latest_signed_version(self):
        return self.versions.filter(status=ReportVersion.Status.SIGNED).order_by("-number").first()


class ReportVersion(models.Model):
    """
    Drafts are editable. Once signed, a version is frozen forever: save() and
    delete() refuse, and `content_hash` lets anyone verify it later. An
    amendment is a NEW version (number+1) with a reason.
    (Note: bulk QuerySet.update() bypasses model methods; add a DB trigger
    before production if you need a hard guarantee.)
    """

    class Status(models.TextChoices):
        DRAFT = "draft", "Draft"
        SIGNED = "signed", "Signed"

    report = models.ForeignKey(Report, on_delete=models.PROTECT, related_name="versions")
    number = models.PositiveIntegerField()
    status = models.CharField(max_length=8, choices=Status.choices, default=Status.DRAFT)
    sections = models.JSONField(default=dict)  # {"findings": "...", "impression": "..."}
    amendment_reason = models.TextField(blank=True)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    signed_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    signed_at = models.DateTimeField(null=True, blank=True)
    content_hash = models.CharField(max_length=64, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["report", "number"], name="uniq_report_version_number")]
        ordering = ["number"]

    def save(self, *args, **kwargs):
        if not self._state.adding:
            persisted = type(self).objects.filter(pk=self.pk).values_list("status", flat=True).first()
            if persisted == self.Status.SIGNED:
                raise Conflict("Signed report versions are immutable.", code="version_immutable")
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise Conflict("Report versions cannot be deleted.", code="version_immutable")
