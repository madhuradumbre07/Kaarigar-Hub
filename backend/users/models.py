from django.db import models
from django.conf import settings 

class UserProfile(models.Model):

    class Role(models.TextChoices):
        BUYER = 'BUYER', 'Buyer'
        ARTISAN = 'ARTISAN', 'Artisan'

    user = models.OneToOneField(
        settings.AUTH_USER_MODEL, 
        on_delete = models.CASCADE, 
        related_name = 'profile'
    )
    role = models.CharField(
        max_length =10, 
        choices=Role.choices,
        default=Role.BUYER
    )
    phone = models.CharField(
        max_length=15,
        blank=True
    )

    store_name = models.CharField(
        max_length=150,
        blank=True
    )

    bio = models.TextField(
        blank=True
    )

    location = models.CharField(
        max_length=150,
        blank=True
    )

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)