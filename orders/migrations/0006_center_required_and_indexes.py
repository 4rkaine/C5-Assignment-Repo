import django.db.models.deletion
from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [("orders", "0005_backfill_default_center")]
    operations = [
        migrations.AlterField(
            model_name="order", name="center",
            field=models.ForeignKey(db_index=False, on_delete=django.db.models.deletion.PROTECT, related_name="orders", to="centers.center")),
        migrations.RemoveIndex(model_name="order", name="order_open_idx"),
        migrations.AddIndex(model_name="order", index=models.Index(
            fields=["center", "-id"], name="order_center_open_idx",
            condition=models.Q(status__in=["ordered", "assigned", "reporting", "amending"]))),
        migrations.AddIndex(model_name="order", index=models.Index(fields=["center", "-id"], name="order_center_idx")),
    ]
