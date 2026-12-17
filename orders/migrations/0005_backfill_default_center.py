from django.db import migrations


def backfill(apps, schema_editor):
    """Existing data predates centers: put every order, and every non-admin user, in one default center."""
    Center, Order, User = apps.get_model("centers", "Center"), apps.get_model("orders", "Order"), apps.get_model("accounts", "User")
    default, _ = Center.objects.get_or_create(code="MAIN", defaults={"name": "Main Imaging Center"})
    Order.objects.filter(center__isnull=True).update(center=default)
    Through = User.centers.through
    Through.objects.bulk_create(
        [Through(user_id=uid, center_id=default.pk) for uid in User.objects.exclude(role="admin").values_list("id", flat=True)],
        ignore_conflicts=True)


class Migration(migrations.Migration):
    dependencies = [("orders", "0004_order_center"), ("accounts", "0003_user_centers"), ("centers", "0001_initial")]
    operations = [migrations.RunPython(backfill, migrations.RunPython.noop)]
