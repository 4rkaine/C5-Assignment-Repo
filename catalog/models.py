from django.conf import settings
from django.db import models

from common.errors import Conflict


class Modality(models.TextChoices):
    CT = "CT", "CT"
    MR = "MR", "MRI"
    XR = "XR", "X-ray"
    US = "US", "Ultrasound"
    MG = "MG", "Mammography"
    NM = "NM", "Nuclear medicine"


class ReportTemplate(models.Model):
    """A named template. Its content lives in immutable ReportTemplateVersions."""
    key = models.SlugField(unique=True)
    name = models.CharField(max_length=200)
    modality = models.CharField(max_length=2, choices=Modality.choices, blank=True)
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return self.name

    def latest_version(self):
        return self.versions.order_by("-version").first()


class ReportTemplateVersion(models.Model):
    """
    Append-only. Reports reference the exact version they were written from,
    so editing a template never changes an existing report.
    `sections` is a list: [{"key": "findings", "title": "Findings", "default_text": ""}]
    """
    template = models.ForeignKey(ReportTemplate, on_delete=models.PROTECT, related_name="versions")
    version = models.PositiveIntegerField()
    sections = models.JSONField(default=list)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["template", "version"], name="uniq_template_version")]

    def save(self, *args, **kwargs):
        if not self._state.adding:
            raise Conflict("Template versions are immutable; create a new version.")
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise Conflict("Template versions cannot be deleted.")

    def __str__(self):
        return f"{self.template.key} v{self.version}"


class Procedure(models.Model):
    """
    Lookup table of orderable scans plus the metadata that drives order-time
    rules (e.g. pregnancy screening) and the default report template.
    """
    code = models.CharField(max_length=32, unique=True)  # e.g. "CT-BRAIN"
    name = models.CharField(max_length=200)  # e.g. "CT brain"
    modality = models.CharField(max_length=2, choices=Modality.choices, db_index=True)
    body_part = models.CharField(max_length=100, blank=True)
    requires_pregnancy_check = models.BooleanField(default=False)
    requires_contrast = models.BooleanField(default=False)
    patient_instructions = models.TextField(blank=True)
    default_template = models.ForeignKey(ReportTemplate, null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return self.name
