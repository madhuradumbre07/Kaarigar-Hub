from datetime import timedelta
from decimal import Decimal

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.utils import timezone
from rest_framework.test import APIClient

from users.models import UserProfile
from products.models import Category, Product

from .models import Order, OrderItem, Payment


User = get_user_model()


class BuyerOrderHistoryTests(TestCase):
    def setUp(self):
        self.buyer = self.create_profile('buyer@example.com', UserProfile.Role.BUYER)
        self.other_buyer = self.create_profile('other-buyer@example.com', UserProfile.Role.BUYER)
        self.artisan = self.create_profile('artisan@example.com', UserProfile.Role.ARTISAN)
        self.client = APIClient()

    @staticmethod
    def create_profile(email, role):
        user = User.objects.create_user(
            username=email,
            email=email,
            password='test-password-123',
        )
        return UserProfile.objects.create(user=user, role=role)

    def create_order(self, buyer, suffix, order_status=Order.Status.PAID, with_payment=True):
        order = Order.objects.create(
            buyer=buyer,
            status=order_status,
            currency='INR',
            subtotal=Decimal('150.00'),
            commission_amount=Decimal('15.00'),
            artisan_earnings=Decimal('135.00'),
            total_amount=Decimal('150.00'),
            commission_rate=Decimal('10.00'),
            idempotency_key=f'order-{suffix}',
            receipt=f'kh-{suffix}',
            razorpay_order_id=f'provider-order-{suffix}',
            expires_at=timezone.now() + timedelta(minutes=15),
        )
        OrderItem.objects.create(
            order=order,
            artisan=self.artisan,
            product_name='Handmade bowl',
            artisan_name='Studio Artisan',
            quantity=2,
            unit_price=Decimal('75.00'),
            gross_amount=Decimal('150.00'),
            commission_amount=Decimal('15.00'),
            artisan_earnings=Decimal('135.00'),
        )
        if with_payment:
            Payment.objects.create(
                order=order,
                razorpay_payment_id=f'provider-payment-{suffix}',
                amount=Decimal('150.00'),
                currency='INR',
                status=Payment.Status.CAPTURED,
                method='upi',
            )
        return order

    def test_order_history_requires_a_buyer_account(self):
        self.assertEqual(self.client.get('/api/payments/orders/').status_code, 401)

        self.client.force_authenticate(user=self.artisan.user)
        self.assertEqual(self.client.get('/api/payments/orders/').status_code, 403)

    def test_buyer_history_is_scoped_and_contains_item_and_payment_details(self):
        own_order = self.create_order(self.buyer, 'buyer-order')
        other_order = self.create_order(self.other_buyer, 'other-order')
        self.client.force_authenticate(user=self.buyer.user)

        response = self.client.get('/api/payments/orders/')

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data['count'], 1)
        self.assertEqual(
            [row['id'] for row in response.data['results']],
            [own_order.pk],
        )
        listed_order = response.data['results'][0]
        self.assertEqual(listed_order['status'], Order.Status.PAID)
        self.assertEqual(listed_order['total_amount'], '150.00')
        self.assertEqual(listed_order['items'][0]['product_name'], 'Handmade bowl')
        self.assertEqual(listed_order['items'][0]['quantity'], 2)
        self.assertEqual(listed_order['items'][0]['unit_price'], '75.00')
        self.assertEqual(listed_order['fulfilment_status'], 'PENDING')
        self.assertEqual(listed_order['items'][0]['fulfilment_status'], 'PENDING')
        self.assertEqual(listed_order['payments'][0]['status'], Payment.Status.CAPTURED)
        self.assertNotIn('razorpay_order_id', listed_order)
        self.assertNotIn('razorpay_payment_id', listed_order['payments'][0])
        self.assertNotEqual(own_order.pk, other_order.pk)

    def test_buyer_can_view_own_order_but_other_buyers_receive_not_found(self):
        own_order = self.create_order(self.buyer, 'visible-order')
        other_order = self.create_order(self.other_buyer, 'private-order')
        self.client.force_authenticate(user=self.buyer.user)

        own_response = self.client.get(f'/api/payments/orders/{own_order.pk}/')
        other_response = self.client.get(f'/api/payments/orders/{other_order.pk}/')

        self.assertEqual(own_response.status_code, 200)
        self.assertEqual(own_response.data['items'][0]['quantity'], 2)
        self.assertEqual(other_response.status_code, 404)

    def test_buyer_can_cancel_pending_order_and_stock_is_restored(self):
        category = Category.objects.create(name='Cancellation pottery')
        product = Product.objects.create(
            name='Cancel bowl',
            description='A bowl',
            price=Decimal('75.00'),
            category=category,
            stock=1,
        )
        order = self.create_order(
            self.buyer,
            'cancel-visible',
            order_status=Order.Status.PENDING_PAYMENT,
            with_payment=False,
        )
        order.stock_reserved = True
        order.save(update_fields=['stock_reserved'])
        item = order.items.get()
        item.product = product
        item.save(update_fields=['product'])
        self.client.force_authenticate(user=self.buyer.user)

        response = self.client.post(
            f'/api/payments/orders/{order.pk}/cancel/'
        )

        order.refresh_from_db()
        product.refresh_from_db()
        self.assertEqual(response.status_code, 200)
        self.assertEqual(order.status, Order.Status.CANCELLED)
        self.assertFalse(order.stock_reserved)
        self.assertEqual(product.stock, 3)

    def test_buyer_cannot_cancel_paid_or_other_buyer_order(self):
        paid_order = self.create_order(self.buyer, 'paid-cannot-cancel')
        other_order = self.create_order(
            self.other_buyer,
            'other-cannot-cancel',
            order_status=Order.Status.PENDING_PAYMENT,
            with_payment=False,
        )
        self.client.force_authenticate(user=self.buyer.user)

        paid_response = self.client.post(
            f'/api/payments/orders/{paid_order.pk}/cancel/'
        )
        other_response = self.client.post(
            f'/api/payments/orders/{other_order.pk}/cancel/'
        )

        self.assertEqual(paid_response.status_code, 409)
        self.assertEqual(other_response.status_code, 404)
        paid_order.refresh_from_db()
        other_order.refresh_from_db()
        self.assertEqual(paid_order.status, Order.Status.PAID)
        self.assertEqual(other_order.status, Order.Status.PENDING_PAYMENT)

    def test_order_history_supports_bounded_pagination(self):
        self.create_order(self.buyer, 'page-one')
        self.create_order(self.buyer, 'page-two')
        self.client.force_authenticate(user=self.buyer.user)

        response = self.client.get('/api/payments/orders/?page_size=1')

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data['count'], 2)
        self.assertEqual(len(response.data['results']), 1)
        self.assertIsNotNone(response.data['next'])

