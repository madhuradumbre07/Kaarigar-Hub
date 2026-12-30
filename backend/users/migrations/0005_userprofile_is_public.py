from django.db import migrations, models


def hide_test_studio(apps, schema_editor):
    UserProfile = apps.get_model('users', 'UserProfile')
    UserProfile.objects.filter(
        store_name__iexact='Test Studio'
    ).update(is_public=False)


class Migration(migrations.Migration):

    dependencies = [
        ('users', '0004_userprofile_storefront_fields'),
    ]

    operations = [
        migrations.AddField(
            model_name='userprofile',
            name='is_public',
            field=models.BooleanField(default=True),
        ),
        migrations.RunPython(hide_test_studio, migrations.RunPython.noop),
    ]
