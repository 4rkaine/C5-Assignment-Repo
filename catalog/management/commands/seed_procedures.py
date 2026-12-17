from django.core.management import call_command
from django.core.management.base import BaseCommand

from catalog.models import Procedure, ReportTemplate, ReportTemplateVersion

# (code, name, modality, body part, pregnancy check, contrast, patient instructions)
PROCEDURES = [
    ("CT-BRAIN", "CT brain", "CT", "Head", False, False, "Remove metal from the head and neck."),
    ("CT-BRAIN-C", "CT brain with contrast", "CT", "Head", True, True, "Fast 4 hours. Tell staff about contrast allergies and kidney disease."),
    ("CT-CHEST", "CT chest", "CT", "Chest", True, False, "Remove metal from the chest area."),
    ("CT-ABD-PELV", "CT abdomen and pelvis", "CT", "Abdomen/Pelvis", True, True, "Fast 4 hours. Drink oral contrast as directed."),
    ("CT-CAP", "CT chest, abdomen and pelvis", "CT", "Chest/Abdomen/Pelvis", True, True, "Fast 4 hours."),
    ("CT-SPINE-L", "CT lumbar spine", "CT", "Spine", True, False, ""),
    ("MR-BRAIN", "MRI brain", "MR", "Head", False, False, "No metal implants without prior clearance. Remove all jewellery."),
    ("MR-BRAIN-C", "MRI brain with contrast", "MR", "Head", True, True, "No metal implants without prior clearance."),
    ("MR-SPINE-L", "MRI lumbar spine", "MR", "Spine", False, False, "No metal implants without prior clearance."),
    ("MR-KNEE", "MRI knee", "MR", "Knee", False, False, "No metal implants without prior clearance."),
    ("MR-SHOULDER", "MRI shoulder", "MR", "Shoulder", False, False, "No metal implants without prior clearance."),
    ("XR-CHEST", "X-ray chest", "XR", "Chest", True, False, "Remove clothing and jewellery above the waist."),
    ("XR-ABD", "X-ray abdomen", "XR", "Abdomen", True, False, ""),
    ("XR-SPINE-L", "X-ray lumbar spine", "XR", "Spine", True, False, ""),
    ("XR-HAND", "X-ray hand", "XR", "Hand", False, False, ""),
    ("XR-KNEE", "X-ray knee", "XR", "Knee", False, False, ""),
    ("US-ABD", "Ultrasound abdomen", "US", "Abdomen", False, False, "Fast 6 hours. Water allowed."),
    ("US-PELV", "Ultrasound pelvis", "US", "Pelvis", False, False, "Arrive with a full bladder."),
    ("US-OBS", "Ultrasound obstetric", "US", "Pelvis", False, False, "Arrive with a full bladder."),
    ("US-NECK", "Ultrasound neck / thyroid", "US", "Neck", False, False, ""),
    ("MG-SCREEN", "Mammogram screening", "MG", "Breast", True, False, "Do not use deodorant or powder on the day."),
    ("NM-BONE", "Bone scan", "NM", "Whole body", True, False, "Drink plenty of fluids after the injection."),
]

DEFAULT_SECTIONS = [
    {"key": "technique", "title": "Technique", "default_text": ""},
    {"key": "comparison", "title": "Comparison", "default_text": ""},
    {"key": "findings", "title": "Findings", "default_text": ""},
    {"key": "impression", "title": "Impression", "default_text": ""},
]


class Command(BaseCommand):
    help = "Seed the procedure catalog and report templates (see seed_templates). Safe to re-run."

    def handle(self, *args, **opts):
        templates = {}
        for mod in sorted({p[2] for p in PROCEDURES}):
            t, _ = ReportTemplate.objects.get_or_create(key=f"default-{mod.lower()}", defaults={"name": f"Default {mod} report", "modality": mod})
            if not t.versions.exists():
                ReportTemplateVersion.objects.create(template=t, version=1, sections=DEFAULT_SECTIONS)
            templates[mod] = t
        created = 0
        for code, name, mod, body, preg, contrast, instr in PROCEDURES:
            _, new = Procedure.objects.get_or_create(code=code, defaults={
                "name": name, "modality": mod, "body_part": body, "requires_pregnancy_check": preg,
                "requires_contrast": contrast, "patient_instructions": instr, "default_template": templates[mod]})
            created += new
        self.stdout.write(self.style.SUCCESS(f"{created} procedures created, {len(PROCEDURES) - created} already present."))
        call_command("seed_templates", stdout=self.stdout)
