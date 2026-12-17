from django.core.management.base import BaseCommand

from catalog.models import Procedure, ReportTemplate, ReportTemplateVersion
from catalog.seed_data import PROCEDURE_TEMPLATES, TEMPLATES


class Command(BaseCommand):
    help = ("Seed report templates with [___] placeholders and link them to procedures. "
            "Templates are append-only: if a template exists with different content, a new version is added.")

    def handle(self, *args, **opts):
        created = bumped = 0
        by_key = {}
        for key, (name, modality, sections) in TEMPLATES.items():
            t, new = ReportTemplate.objects.get_or_create(key=key, defaults={"name": name, "modality": modality})
            created += new
            latest = t.latest_version()
            if latest is None or latest.sections != sections:
                ReportTemplateVersion.objects.create(template=t, version=(latest.version + 1) if latest else 1, sections=sections)
                bumped += 0 if new else 1
            by_key[key] = t
        linked = 0
        for code, key in PROCEDURE_TEMPLATES.items():
            linked += Procedure.objects.filter(code=code).exclude(default_template=by_key[key]).update(default_template=by_key[key])
        self.stdout.write(self.style.SUCCESS(
            f"{created} templates created, {bumped} new versions added, {linked} procedures linked."))
