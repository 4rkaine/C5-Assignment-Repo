from django.core.management.base import BaseCommand

from accounts.models import Role, User
from centers.models import Center
from catalog.models import Procedure, ReportTemplate, ReportTemplateVersion
from patients.models import Patient

# email, role, centers (codes). Admin is platform-wide.
CENTERS = [("DT", "Downtown Imaging"), ("NS", "Northside Imaging")]
USERS = [("desk@example.test", Role.FRONT_DESK, ["DT"]), ("staff@example.test", Role.STAFF, ["DT"]),
         ("desk2@example.test", Role.FRONT_DESK, ["NS"]), ("staff2@example.test", Role.STAFF, ["NS"]),
         ("rad1@example.test", Role.RADIOLOGIST, ["DT", "NS"]), ("rad2@example.test", Role.RADIOLOGIST, ["NS"]),
         ("admin@example.test", Role.ADMIN, [])]


class Command(BaseCommand):
    help = "Create demo users (one per role), a template, two procedures and a patient. Safe to re-run."

    def handle(self, *args, **opts):
        centers = {code: Center.objects.get_or_create(code=code, defaults={"name": name})[0] for code, name in CENTERS}
        for email, role, codes in USERS:
            u, _ = User.objects.get_or_create(email=email, defaults={"username": email.split("@")[0], "role": role})
            u.centers.set([centers[c] for c in codes])
            self.stdout.write(f"{role:12} {u.email}  {', '.join(codes) or 'all centers'}")
        t, _ = ReportTemplate.objects.get_or_create(key="ct-brain", defaults={"name": "CT brain", "modality": "CT"})
        if not t.versions.exists():
            ReportTemplateVersion.objects.create(template=t, version=1, sections=[
                {"key": "technique", "title": "Technique", "default_text": "Non-contrast CT of the brain."},
                {"key": "findings", "title": "Findings", "default_text": ""},
                {"key": "impression", "title": "Impression", "default_text": ""}])
        Procedure.objects.get_or_create(code="CT-BRAIN", defaults={"name": "CT brain", "modality": "CT", "body_part": "Head", "default_template": t})
        Procedure.objects.get_or_create(code="XR-CHEST", defaults={"name": "X-ray chest", "modality": "XR", "body_part": "Chest", "requires_pregnancy_check": True})
        Patient.objects.get_or_create(mrn="MRN0001", defaults={"first_name": "Alex", "last_name": "Demo", "date_of_birth": "1980-01-01", "sex": "F"})
        self.stdout.write(self.style.SUCCESS("Seeded. Log in with any email above; the code is 9999 (OTP_FIXED_CODE)."))
