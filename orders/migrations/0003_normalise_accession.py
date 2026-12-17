from django.db import migrations
from django.db.models.functions import Upper


def normalise(apps, schema_editor):
    O = apps.get_model("orders", "Order")
    O.objects.exclude(accession_number=Upper("accession_number")).update(accession_number=Upper("accession_number"))


class Migration(migrations.Migration):
    dependencies = [("orders", "0002_search_indexes")]
    operations = [migrations.RunPython(normalise, migrations.RunPython.noop)]
