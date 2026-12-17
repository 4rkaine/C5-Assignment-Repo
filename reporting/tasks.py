from datetime import timedelta

from celery import shared_task
from django.conf import settings
from django.db.models import Max
from django.utils import timezone

from .models import Report, ReportVersion


@shared_task
def archive_stale_reports():
    """
    Mark reports whose latest signature is older than REPORT_ARCHIVE_AFTER_DAYS
    as archived. Placeholder: once there is a file store, this is where
    content moves to cold storage.
    """
    cutoff = timezone.now() - timedelta(days=settings.REPORT_ARCHIVE_AFTER_DAYS)
    stale = (
        Report.objects.filter(archived_at__isnull=True, versions__status=ReportVersion.Status.SIGNED)
        .annotate(last_signed=Max("versions__signed_at"))
        .filter(last_signed__lt=cutoff)
        .values_list("pk", flat=True)
    )
    return Report.objects.filter(pk__in=list(stale)).update(archived_at=timezone.now())
