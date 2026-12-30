from decimal import Decimal

from django.contrib.auth import get_user_model
from django.test import TestCase
from rest_framework.test import APIClient

from products.models import Category, Product

from .models import CustomRequest, UserProfile


User = get_user_model()


class CartAndCustomRequestEdgeTests(TestCase):
    def setUp(self):
        self.buyer = self.create_profile('edge-buyer@example.com', UserProfile.Role.BUYER)
        self.artisan = self.create_profile('edge-artisan@example.com', UserProfile.Role.ARTISAN)
        self.other_artisan = self.create_profile('edge-other@example.com', UserProfile.Role.ARTISAN)
        self.third_party = self.create_profile('edge-third@example.com', UserProfile.Role.BUYER)
        self.category = Category.objects.create(name='Textiles')
        self.product = Product.objects.create(
            name='Woven Tote',
            description='A handmade tote',
            price=Decimal('400.00'),
            category=self.category,
            stock=2,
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
        return UserProfile.objects.create(
            user=user,
            role=role,
            store_name='Edge Studio' if role == UserProfile.Role.ARTISAN else '',
        )

    def test_cart_rejects_quantity_above_stock_and_removal_succeeds(self):
        self.client.force_authenticate(user=self.buyer.user)

        over_stock = self.client.post(
            '/api/users/cart/',
            {'product': self.product.pk, 'quantity': 3},
            format='json',
        )
        self.assertEqual(over_stock.status_code, 400)

        added = self.client.post(
            '/api/users/cart/',
            {'product': self.product.pk, 'quantity': 2},
            format='json',
        )
        self.assertEqual(added.status_code, 201)

        update_over_stock = self.client.patch(
            f'/api/users/cart/{self.product.pk}/',
            {'quantity': 3},
            format='json',
        )
        self.assertEqual(update_over_stock.status_code, 400)

        removed = self.client.delete(
            f'/api/users/cart/{self.product.pk}/'
        )
        self.assertEqual(removed.status_code, 204)

    def test_artisan_cannot_use_buyer_cart(self):
        self.client.force_authenticate(user=self.artisan.user)

        response = self.client.post(
            '/api/users/cart/',
            {'product': self.product.pk, 'quantity': 1},
            format='json',
        )

        self.assertEqual(response.status_code, 403)

    def test_custom_request_participant_permissions_and_closed_messages(self):
        self.client.force_authenticate(user=self.buyer.user)
        created = self.client.post(
            '/api/users/custom-requests/',
            {
                'artisan': self.artisan.pk,
                'title': 'Custom tote',
                'description': 'Add embroidered initials',
                'quantity': 1,
            },
            format='json',
        )
        self.assertEqual(created.status_code, 201)
        request_id = created.data['id']

        self.client.force_authenticate(user=self.third_party.user)
        third_party_detail = self.client.get(
            f'/api/users/custom-requests/{request_id}/'
        )
        self.assertEqual(third_party_detail.status_code, 404)

        self.client.force_authenticate(user=self.artisan.user)
        accepted = self.client.patch(
            f'/api/users/custom-requests/{request_id}/',
            {'status': CustomRequest.Status.DECLINED},
            format='json',
        )
        self.assertEqual(accepted.status_code, 200)

        closed_message = self.client.post(
            f'/api/users/custom-requests/{request_id}/messages/',
            {'body': 'This should not be accepted'},
            format='json',
        )
        self.assertEqual(closed_message.status_code, 400)

        self.client.force_authenticate(user=self.other_artisan.user)
        other_status = self.client.patch(
            f'/api/users/custom-requests/{request_id}/',
            {'status': CustomRequest.Status.ACCEPTED},
            format='json',
        )
        self.assertEqual(other_status.status_code, 404)
