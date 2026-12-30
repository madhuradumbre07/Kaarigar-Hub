from datetime import timedelta
from decimal import Decimal

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.utils import timezone
from rest_framework.test import APIClient

from products.models import Category, Product
from users.models import UserProfile

from .models import Order, OrderItem


User = get_user_model()


class ArtisanOrderManagementTests(TestCase):
    def setUp(self):
        self.artisan = self.create_profile('artisan@example.com', UserProfile.Role.ARTISAN)
        self.other_artisan = self.create_profile('other-artisan@example.com', UserProfile.Role.ARTISAN)
        self.buyer = self.create_profile('buyer@example.com', UserProfile.Role.BUYER)
        self.category = Category.objects.create(name='Handmade')
        self.product = Product.objects.create(
            name='Clay bowl',
            description='A handmade bowl',
            price=Decimal('100.00'),
            category=self.category,
            stock=5,
            artisan=self.artisan,
        )
        self.other_product = Product.objects.create(
            name='Woven basket',
            description='A handmade basket',
            price=Decimal('200.00'),
            category=self.category,
            stock=3,
            artisan=self.other_artisan,
        )
        self.order = self.create_order('artisan-order')
        self.own_item = OrderItem.objects.create(
            order=self.order,
            product=self.product,
            artisan=self.artisan,
            product_name=self.product.name,
            artisan_name='Clay Studio',
            quantity=1,
            unit_price=Decimal('100.00'),
            gross_amount=Decimal('100.00'),
            commission_amount=Decimal('10.00'),
            artisan_earnings=Decimal('90.00'),
        )
        self.other_item = OrderItem.objects.create(
            order=self.order,
            product=self.other_product,
            artisan=self.other_artisan,
            product_name=self.other_product.name,
            artisan_name='Basket Studio',
            quantity=1,
            unit_price=Decimal('200.00'),
            gross_amount=Decimal('200.00'),
            commission_amount=Decimal('20.00'),
            artisan_earnings=Decimal('180.00'),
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

    def create_order(self, suffix):
        return Order.objects.create(
            buyer=self.buyer,
            status=Order.Status.PAID,
            currency='INR',
            subtotal=Decimal('300.00'),
            commission_amount=Decimal('30.00'),
            artisan_earnings=Decimal('270.00'),
            total_amount=Decimal('300.00'),
            commission_rate=Decimal('10.00'),
            idempotency_key=f'order-{suffix}',
            receipt=f'kh-{suffix}',
            razorpay_order_id=f'provider-order-{suffix}',
            expires_at=timezone.now() + timedelta(minutes=15),
        )

    def test_artisan_order_list_requires_artisan_account(self):
        self.assertEqual(self.client.get('/api/payments/artisan/orders/').status_code, 401)

        self.client.force_authenticate(user=self.buyer.user)
        self.assertEqual(self.client.get('/api/payments/artisan/orders/').status_code, 403)

    def test_artisan_list_and_detail_only_include_owned_items(self):
        self.client.force_authenticate(user=self.artisan.user)

        list_response = self.client.get('/api/payments/artisan/orders/')
        detail_response = self.client.get(
            f'/api/payments/artisan/orders/{self.order.pk}/'
        )

        self.assertEqual(list_response.status_code, 200)
        self.assertEqual(list_response.data['count'], 1)
        listed_order = list_response.data['results'][0]
        self.assertEqual([item['id'] for item in listed_order['items']], [self.own_item.pk])
        self.assertNotIn(self.other_item.pk, [item['id'] for item in listed_order['items']])
        self.assertNotIn('buyer', listed_order)

        self.assertEqual(detail_response.status_code, 200)
        self.assertEqual(
            [item['product_name'] for item in detail_response.data['items']],
            [self.product.name],
        )

    def test_artisan_cannot_view_order_that_contains_only_other_artisan_items(self):
        private_order = self.create_order('private-order')
        OrderItem.objects.create(
            order=private_order,
            product=self.other_product,
            artisan=self.other_artisan,
            product_name=self.other_product.name,
            quantity=1,
            unit_price=Decimal('200.00'),
            gross_amount=Decimal('200.00'),
            commission_amount=Decimal('20.00'),
            artisan_earnings=Decimal('180.00'),
        )
        self.client.force_authenticate(user=self.artisan.user)

        response = self.client.get(
            f'/api/payments/artisan/orders/{private_order.pk}/'
        )

        self.assertEqual(response.status_code, 404)

    def test_artisan_can_update_owned_item_fulfilment_status(self):
        self.client.force_authenticate(user=self.artisan.user)

        updates = ['PROCESSING', 'PACKED', 'SHIPPED']
        for new_status in updates:
            response = self.client.patch(
                (
                    f'/api/payments/artisan/orders/{self.order.pk}/'
                    f'items/{self.own_item.pk}/fulfilment/'
                ),
                {'fulfilment_status': new_status},
                format='json',
            )
            self.assertEqual(response.status_code, 200)
        self.own_item.refresh_from_db()
        self.assertEqual(
            self.own_item.fulfilment_status,
            OrderItem.FulfilmentStatus.SHIPPED,
        )
        self.assertEqual(
            [item['id'] for item in response.data['items']],
            [self.own_item.pk],
        )
        self.assertEqual(
            list(self.own_item.fulfilment_history.values_list('status', flat=True)),
            updates,
        )

        self.client.force_authenticate(user=self.buyer.user)
        buyer_response = self.client.get(
            f'/api/payments/orders/{self.order.pk}/'
        )
        self.assertEqual(buyer_response.status_code, 200)
        self.assertEqual(
            buyer_response.data['fulfilment_status'],
            OrderItem.FulfilmentStatus.PENDING,
        )
        visible_item = buyer_response.data['items'][0]
        self.assertEqual(
            visible_item['fulfilment_status'],
            OrderItem.FulfilmentStatus.SHIPPED,
        )

    def test_artisan_cannot_skip_fulfilment_status(self):
        self.client.force_authenticate(user=self.artisan.user)

        response = self.client.patch(
            (
                f'/api/payments/artisan/orders/{self.order.pk}/'
                f'items/{self.own_item.pk}/fulfilment/'
            ),
            {'fulfilment_status': 'SHIPPED'},
            format='json',
        )

        self.assertEqual(response.status_code, 409)
        self.own_item.refresh_from_db()
        self.assertEqual(
            self.own_item.fulfilment_status,
            OrderItem.FulfilmentStatus.PENDING,
        )

    def test_artisan_cannot_move_fulfilment_status_backward(self):
        self.own_item.fulfilment_status = OrderItem.FulfilmentStatus.SHIPPED
        self.own_item.save(update_fields=['fulfilment_status'])
        self.client.force_authenticate(user=self.artisan.user)

        response = self.client.patch(
            (
                f'/api/payments/artisan/orders/{self.order.pk}/'
                f'items/{self.own_item.pk}/fulfilment/'
            ),
            {'fulfilment_status': 'PACKED'},
            format='json',
        )

        self.assertEqual(response.status_code, 409)

    def test_artisan_cannot_update_another_artisan_item(self):
        self.client.force_authenticate(user=self.artisan.user)

        response = self.client.patch(
            (
                f'/api/payments/artisan/orders/{self.order.pk}/'
                f'items/{self.other_item.pk}/fulfilment/'
            ),
            {'fulfilment_status': 'DELIVERED'},
            format='json',
        )

        self.assertEqual(response.status_code, 404)
        self.other_item.refresh_from_db()
        self.assertEqual(
            self.other_item.fulfilment_status,
            OrderItem.FulfilmentStatus.PENDING,
        )

    def test_invalid_fulfilment_status_is_rejected(self):
        self.client.force_authenticate(user=self.artisan.user)

        response = self.client.patch(
            (
                f'/api/payments/artisan/orders/{self.order.pk}/'
                f'items/{self.own_item.pk}/fulfilment/'
            ),
            {'fulfilment_status': 'UNKNOWN'},
            format='json',
        )

        self.assertEqual(response.status_code, 400)

    def test_unpaid_order_fulfilment_cannot_be_updated(self):
        self.order.status = Order.Status.PENDING_PAYMENT
        self.order.save(update_fields=['status'])
        self.client.force_authenticate(user=self.artisan.user)

        response = self.client.patch(
            (
                f'/api/payments/artisan/orders/{self.order.pk}/'
                f'items/{self.own_item.pk}/fulfilment/'
            ),
            {'fulfilment_status': 'PROCESSING'},
            format='json',
        )

        self.assertEqual(response.status_code, 409)
