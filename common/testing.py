from django.contrib.auth import get_user_model
from rest_framework.test import APIClient

from catalog.models import Procedure, ReportTemplate, ReportTemplateVersion
from centers.models import Center
from patients.models import Patient

U = get_user_model()


def make_world():
    users = {r: U.objects.create(username=r, email=f"{r}@example.test", role=r)
             for r in ("front_desk", "staff", "radiologist", "admin")}
    users["rad2"] = U.objects.create(username="rad2", email="rad2@example.test", role="radiologist")
    center, _ = Center.objects.get_or_create(code="MAIN", defaults={"name": "Main Imaging"})  # the migration also creates MAIN
    for r, u in users.items():
        if r != "admin":
            u.centers.add(center)  # everyone works at the one default center; admin is platform-wide
    patient = Patient.objects.create(mrn="M1", first_name="A", last_name="B", date_of_birth="1980-01-01", sex="M")
    t = ReportTemplate.objects.create(key="ct-brain", name="CT brain")
    ReportTemplateVersion.objects.create(template=t, version=1, sections=[
        {"key": "findings", "title": "Findings", "default_text": ""},
        {"key": "impression", "title": "Impression", "default_text": ""}])
    proc = Procedure.objects.create(code="CT-BRAIN", name="CT brain", modality="CT", default_template=t)
    return users, patient, proc


def client_for(user):
    c = APIClient()
    c.force_authenticate(user)
    return c


def make_center(code, *members):
    """A second center, with `members` (users) working there."""
    c = Center.objects.create(code=code, name=f"{code} Imaging")
    for u in members:
        u.centers.add(c)
        u.__dict__.pop("center_ids", None)  # drop the cached membership
    return c
