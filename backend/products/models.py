from django.db import models
from users.models import UserProfile

class Category(models.Model):
    name = models.CharField(max_length=100)
    description = models.TextField(blank=True)

    def __str__(self):
        return self.name


class Product(models.Model):
    name = models.CharField(max_length=200)
    description = models.TextField()
    price = models.DecimalField(max_digits=10, decimal_places=2)
    category = models.ForeignKey(Category, on_delete=models.CASCADE)
    stock = models.PositiveIntegerField(default=0)
    created_at = models.DateTimeField(auto_now_add=True)

    artisan = models.ForeignKey(
    UserProfile,
    on_delete=models.CASCADE,
    related_name='products',
    limit_choices_to={'role': 'ARTISAN'},
    null=True,
    blank=True
)
    image = models.ImageField(
    upload_to='products/',
    null=True,
    blank=True
)
    

    def __str__(self):
        return self.name