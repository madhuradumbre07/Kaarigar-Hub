from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('users', '0003_userprofile_craft_specialisation'),
    ]

    operations = [
        migrations.AddField(
            model_name='userprofile',
            name='profile_photo',
            field=models.ImageField(blank=True, null=True, upload_to='artisans/profiles/'),
        ),
        migrations.AddField(
            model_name='userprofile',
            name='cover_image',
            field=models.ImageField(blank=True, null=True, upload_to='artisans/covers/'),
        ),
        migrations.AddField(
            model_name='userprofile',
            name='craft_image',
            field=models.ImageField(blank=True, null=True, upload_to='artisans/craft/'),
        ),
        migrations.AddField(
            model_name='userprofile',
            name='story_heading',
            field=models.CharField(blank=True, max_length=200),
        ),
        migrations.AddField(
            model_name='userprofile',
            name='techniques',
            field=models.TextField(blank=True),
        ),
        migrations.AddField(
            model_name='userprofile',
            name='inspiration',
            field=models.TextField(blank=True),
        ),
    ]
