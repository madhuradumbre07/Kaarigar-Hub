from decimal import Decimal

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.core.files.uploadedfile import SimpleUploadedFile
from rest_framework.test import APIClient

from users.models import UserProfile

from .models import Category, Product


User = get_user_model()


class ProductApiPermissionTests(TestCase):
    def setUp(self):
        self.category = Category.objects.create(name='Pottery')
        self.buyer = self.create_profile('buyer-product@example.com', UserProfile.Role.BUYER)
        self.artisan = self.create_profile('artisan-product@example.com', UserProfile.Role.ARTISAN)
        self.other_artisan = self.create_profile('other-artisan-product@example.com', UserProfile.Role.ARTISAN)
        self.product = Product.objects.create(
            name='Clay Mug',
            description='A handmade mug',
            price=Decimal('500.00'),
            category=self.category,
            stock=5,
            artisan=self.artisan,
        )
        self.client = APIClient()

    @staticmethod
    def create_profile(email, role):
        user = User.objects.create_user(
            username=email,
            email=email,
            password='test-password-123',
        )
        return UserProfile.objects.create(user=user, role=role)

    def test_product_catalog_is_public_and_filterable(self):
        response = self.client.get(
            f'/api/products/?search=Mug&category={self.category.pk}'
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data['count'], 1)
        self.assertEqual(response.data['results'][0]['name'], 'Clay Mug')

    def test_oversized_product_image_is_rejected(self):
        self.client.force_authenticate(user=self.artisan.user)
        oversized = SimpleUploadedFile(
            'large.jpg',
            b'x' * (5 * 1024 * 1024 + 1),
            content_type='image/jpeg',
        )

        response = self.client.patch(
            f'/api/products/{self.product.pk}/',
            {'image': oversized},
            format='multipart',
        )

        self.assertEqual(response.status_code, 400)

    def test_buyer_cannot_create_product(self):
        self.client.force_authenticate(user=self.buyer.user)

        response = self.client.post(
            '/api/products/',
            {
                'name': 'Forbidden Product',
                'description': 'Buyer must not create this',
                'price': '100.00',
                'stock': 2,
                'category': self.category.pk,
            },
            format='json',
        )

        self.assertEqual(response.status_code, 403)

    def test_only_the_owning_artisan_can_update_or_delete_product(self):
        self.client.force_authenticate(user=self.artisan.user)
        own_response = self.client.patch(
            f'/api/products/{self.product.pk}/',
            {'price': '550.00'},
            format='json',
        )
        self.assertEqual(own_response.status_code, 200)

        self.client.force_authenticate(user=self.other_artisan.user)
        update_response = self.client.patch(
            f'/api/products/{self.product.pk}/',
            {'stock': 99},
            format='json',
        )
        delete_response = self.client.delete(
            f'/api/products/{self.product.pk}/'
        )

        self.assertEqual(update_response.status_code, 403)
        self.assertEqual(delete_response.status_code, 403)
        self.product.refresh_from_db()
        self.assertEqual(self.product.stock, 5)
