from decimal import Decimal

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.utils import timezone
from rest_framework.test import APIClient

from products.models import Category, Product
from users.models import CustomRequest, UserProfile

from .models import Order, OrderItem, Payment, Refund, SimulatedPayout


User = get_user_model()


class AdminDashboardTests(TestCase):
    def setUp(self):
        self.admin = User.objects.create_user(
            username='staff-admin',
            email='staff@example.com',
            password='test-password-123',
            is_staff=True,
        )
        self.buyer_user = User.objects.create_user(
            username='buyer-one',
            email='buyer@example.com',
            password='test-password-123',
        )
        self.artisan_user = User.objects.create_user(
            username='artisan-one',
            email='artisan@example.com',
            password='test-password-123',
        )
        self.buyer = UserProfile.objects.create(
            user=self.buyer_user,
            role=UserProfile.Role.BUYER,
        )
        self.artisan = UserProfile.objects.create(
            user=self.artisan_user,
            role=UserProfile.Role.ARTISAN,
            store_name='Clay Studio',
        )
        self.category = Category.objects.create(name='Pottery')
        self.product = Product.objects.create(
            name='Handmade cup',
            description='A handmade cup.',
            price=Decimal('25.00'),
            category=self.category,
            stock=3,
            artisan=self.artisan,
        )
        self.order = Order.objects.create(
            buyer=self.buyer,
            status=Order.Status.PAID,
            subtotal=Decimal('25.00'),
            commission_amount=Decimal('2.50'),
            artisan_earnings=Decimal('22.50'),
            total_amount=Decimal('25.00'),
            commission_rate=Decimal('10.00'),
            idempotency_key='dashboard-order',
            receipt='kh-dashboard-order',
            expires_at=timezone.now(),
        )
        OrderItem.objects.create(
            order=self.order,
            product=self.product,
            artisan=self.artisan,
            product_name=self.product.name,
            artisan_name=self.artisan.store_name,
            quantity=1,
            unit_price=Decimal('25.00'),
            gross_amount=Decimal('25.00'),
            commission_amount=Decimal('2.50'),
            artisan_earnings=Decimal('22.50'),
        )
        self.payment = Payment.objects.create(
            order=self.order,
            razorpay_payment_id='pay-dashboard-test',
            amount=Decimal('25.00'),
            status=Payment.Status.CAPTURED,
            method='upi',
        )
        Refund.objects.create(
            order=self.order,
            payment=self.payment,
            amount=Decimal('5.00'),
            idempotency_key='dashboard-refund',
            status=Refund.Status.PROCESSED,
        )
        SimulatedPayout.objects.create(
            order=self.order,
            artisan=self.artisan,
            gross_amount=Decimal('25.00'),
            commission_amount=Decimal('2.50'),
            amount=Decimal('22.50'),
        )
        CustomRequest.objects.create(
            buyer=self.buyer,
            artisan=self.artisan,
            title='Custom vase',
            description='A blue ceramic vase.',
            preferred_budget=Decimal('100.00'),
            quantity=1,
        )
        self.client = APIClient()

    def test_dashboard_endpoint_is_staff_only(self):
        self.assertEqual(self.client.get('/api/admin/dashboard/').status_code, 401)

        self.client.force_authenticate(user=self.buyer_user)
        self.assertEqual(self.client.get('/api/admin/dashboard/').status_code, 403)

    def test_staff_can_read_real_overview_and_management_data(self):
        self.client.force_authenticate(user=self.admin)

        overview = self.client.get('/api/admin/dashboard/')
        self.assertEqual(overview.status_code, 200)
        self.assertEqual(overview.data['stats'], {
            'buyers': 1,
            'artisans': 1,
            'products': 1,
            'categories': 1,
            'orders': 1,
            'payments': 1,
            'simulated_payouts': 1,
            'refunds': 1,
            'custom_requests': 1,
        })

        users = self.client.get('/api/admin/dashboard/?section=users')
        self.assertEqual(users.status_code, 200)
        buyer_row = next(row for row in users.data['results'] if row['role'] == 'BUYER')
        self.assertEqual(buyer_row['username'], 'buyer-one')
        self.assertNotIn('password', buyer_row)

        products = self.client.get('/api/admin/dashboard/?section=products')
        self.assertEqual(products.data['results'][0]['category_name'], 'Pottery')
        self.assertEqual(products.data['results'][0]['artisan_name'], 'Clay Studio')
        self.assertEqual(products.data['categories'], [{'id': self.category.pk, 'name': 'Pottery'}])

        orders = self.client.get('/api/admin/dashboard/?section=orders')
        self.assertEqual(orders.data['results'][0]['items'][0]['product_name'], 'Handmade cup')
        self.assertEqual(orders.data['results'][0]['refundable_amount'], Decimal('20.00'))
        self.assertTrue(orders.data['results'][0]['has_captured_payment'])

        payments = self.client.get('/api/admin/dashboard/?section=payments')
        self.assertEqual(payments.data['results'][0]['transaction_id'], 'pay-dashboard-test')

        refunds = self.client.get('/api/admin/dashboard/?section=refunds')
        self.assertEqual(refunds.data['results'][0]['order_reference'], 'kh-dashboard-order')

        requests = self.client.get('/api/admin/dashboard/?section=requests')
        self.assertEqual(requests.data['results'][0]['artisan_name'], 'Clay Studio')
        self.assertEqual(requests.data['results'][0]['status'], CustomRequest.Status.PENDING)

    def test_unknown_section_is_rejected(self):
        self.client.force_authenticate(user=self.admin)
        response = self.client.get('/api/admin/dashboard/?section=accounts')
        self.assertEqual(response.status_code, 400)
