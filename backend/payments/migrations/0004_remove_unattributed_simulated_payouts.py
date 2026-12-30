from django.db import migrations


def remove_unattributed_payouts(apps, schema_editor):
    OrderItem = apps.get_model('payments', 'OrderItem')
    SimulatedPayout = apps.get_model('payments', 'SimulatedPayout')
    database = schema_editor.connection.alias
    incomplete_order_ids = (
        OrderItem.objects.using(database)
        .filter(artisan__isnull=True)
        .values_list('order_id', flat=True)
    )
    SimulatedPayout.objects.using(database).filter(
        order_id__in=incomplete_order_ids
    ).delete()


class Migration(migrations.Migration):

    dependencies = [
        ('payments', '0003_simulatedpayout'),
    ]

    operations = [
        migrations.RunPython(remove_unattributed_payouts, migrations.RunPython.noop),
    ]
