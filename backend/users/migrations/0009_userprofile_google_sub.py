from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('users', '0008_cartitem'),
    ]

    operations = [
        migrations.AddField(
            model_name='userprofile',
            name='google_sub',
            field=models.CharField(blank=True, max_length=255, null=True, unique=True),
        ),
    ]
