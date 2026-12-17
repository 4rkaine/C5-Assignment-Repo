from django.db import migrations
from django.db.models import F
from django.db.models.functions import Lower, Upper


def normalise(apps, schema_editor):
    """MRN and names UPPERCASE, email lowercase (what Patient.save now enforces). Only rows that differ are touched."""
    P = apps.get_model("patients", "Patient")
    P.objects.exclude(mrn=Upper("mrn"), first_name=Upper("first_name"), last_name=Upper("last_name")).update(
        mrn=Upper("mrn"), first_name=Upper("first_name"), last_name=Upper("last_name"))
    P.objects.exclude(email=Lower("email")).update(email=Lower("email"))


class Migration(migrations.Migration):
    dependencies = [("patients", "0002_search_indexes")]
    operations = [migrations.RunPython(normalise, migrations.RunPython.noop)]
