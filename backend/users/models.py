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
    google_sub = models.CharField(
        max_length=255,
        unique=True,
        null=True,
        blank=True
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
    craft_specialisation = models.CharField(
        max_length=150,
        blank=True
    )
    profile_photo = models.ImageField(
        upload_to='artisans/profiles/',
        null=True,
        blank=True
    )
    cover_image = models.ImageField(
        upload_to='artisans/covers/',
        null=True,
        blank=True
    )
    craft_image = models.ImageField(
        upload_to='artisans/craft/',
        null=True,
        blank=True
    )
    story_heading = models.CharField(
        max_length=200,
        blank=True
    )
    techniques = models.TextField(
        blank=True
    )
    inspiration = models.TextField(
        blank=True
    )
    is_public = models.BooleanField(
        default=True
    )

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)


class WishlistItem(models.Model):
    buyer = models.ForeignKey(
        UserProfile,
        on_delete=models.CASCADE,
        related_name='wishlist_items'
    )
    product = models.ForeignKey(
        'products.Product',
        on_delete=models.CASCADE,
        related_name='wishlist_items'
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=['buyer', 'product'],
                name='unique_buyer_product_wishlist'
            )
        ]
        ordering = ['-created_at', '-id']

    def __str__(self):
        return f"{self.buyer_id}: {self.product_id}"


class CustomRequest(models.Model):
    class Status(models.TextChoices):
        PENDING = 'PENDING', 'Pending'
        ACCEPTED = 'ACCEPTED', 'Accepted'
        DECLINED = 'DECLINED', 'Declined'
        COMPLETED = 'COMPLETED', 'Completed'

    buyer = models.ForeignKey(
        UserProfile,
        on_delete=models.CASCADE,
        related_name='custom_requests'
    )
    artisan = models.ForeignKey(
        UserProfile,
        on_delete=models.CASCADE,
        related_name='incoming_custom_requests'
    )
    title = models.CharField(max_length=200)
    description = models.TextField()
    preferred_budget = models.DecimalField(
        max_digits=10,
        decimal_places=2,
        null=True,
        blank=True
    )
    quantity = models.PositiveIntegerField(default=1)
    occasion = models.CharField(max_length=150, blank=True)
    reference_image = models.ImageField(
        upload_to='custom_requests/references/',
        null=True,
        blank=True
    )
    status = models.CharField(
        max_length=10,
        choices=Status.choices,
        default=Status.PENDING
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-updated_at', '-id']

    def __str__(self):
        return self.title


class CustomMessage(models.Model):
    request = models.ForeignKey(
        CustomRequest,
        on_delete=models.CASCADE,
        related_name='messages'
    )
    sender = models.ForeignKey(
        UserProfile,
        on_delete=models.CASCADE,
        related_name='custom_messages'
    )
    body = models.TextField()
    is_read = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['created_at', 'id']

    def __str__(self):
        return f"{self.request_id}: {self.sender_id}"


class CartItem(models.Model):
    buyer = models.ForeignKey(
        UserProfile,
        on_delete=models.CASCADE,
        related_name='cart_items'
    )
    product = models.ForeignKey(
        'products.Product',
        on_delete=models.CASCADE,
        related_name='cart_items'
    )
    quantity = models.PositiveIntegerField(default=1)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=['buyer', 'product'],
                name='unique_buyer_product_cart'
            )
        ]
        ordering = ['-updated_at', '-id']

    def __str__(self):
        return f"{self.buyer_id}: {self.product_id}"