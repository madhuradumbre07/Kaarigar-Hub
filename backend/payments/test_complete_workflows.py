from decimal import Decimal
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.test import TestCase
from rest_framework.test import APIClient

from products.models import Category, Product
from users.models import CustomRequest, UserProfile

from .models import OrderItem, Payment


User = get_user_model()


class MarketplaceEndToEndWorkflowTests(TestCase):
    def setUp(self):
        self.client = APIClient()
        self.category = Category.objects.create(name='Ceramics')

    def register(self, username, email, role):
        return self.client.post(
            '/api/users/register/',
            {
                'username': username,
                'email': email,
                'password': 'StrongPass123!',
                'role': role,
            },
            format='json',
        )

    def test_buyer_artisan_checkout_tracking_and_custom_request_workflow(self):
        artisan_registration = self.register(
            'e2e-artisan',
            'e2e-artisan@example.com',
            UserProfile.Role.ARTISAN,
        )
        buyer_registration = self.register(
            'e2e-buyer',
            'e2e-buyer@example.com',
            UserProfile.Role.BUYER,
        )
        self.assertEqual(artisan_registration.status_code, 201)
        self.assertEqual(buyer_registration.status_code, 201)

        artisan_user = User.objects.get(email='e2e-artisan@example.com')
        buyer_user = User.objects.get(email='e2e-buyer@example.com')
        artisan = artisan_user.profile
        artisan.store_name = 'Complete Craft'
        artisan.location = 'Pune'
        artisan.bio = 'Handmade ceramics'
        artisan.craft_specialisation = 'Ceramics'
        artisan.save()

        artisan_login = self.client.post(
            '/api/token/',
            {
                'email': 'e2e-artisan@example.com',
                'password': 'StrongPass123!',
            },
            format='json',
        )
        buyer_login = self.client.post(
            '/api/token/',
            {
                'email': 'e2e-buyer@example.com',
                'password': 'StrongPass123!',
            },
            format='json',
        )
        self.assertEqual(artisan_login.status_code, 200)
        self.assertEqual(buyer_login.status_code, 200)

        self.client.force_authenticate(user=artisan_user)
        create_product = self.client.post(
            '/api/products/',
            {
                'name': 'Blue Ceramic Mug',
                'description': 'A handmade mug',
                'price': '500.00',
                'stock': 5,
                'category': self.category.pk,
            },
            format='multipart',
        )
        self.assertEqual(create_product.status_code, 201)
        product = Product.objects.get(name='Blue Ceramic Mug')

        self.client.force_authenticate(user=buyer_user)
        browse = self.client.get('/api/products/')
        detail = self.client.get(f'/api/products/{product.pk}/')
        filtered = self.client.get(
            f'/api/products/?search=Mug&category={self.category.pk}'
        )
        self.assertEqual(browse.status_code, 200)
        self.assertEqual(detail.status_code, 200)
        self.assertEqual(filtered.status_code, 200)
        self.assertTrue(
            any(row['id'] == product.pk for row in filtered.data['results'])
        )

        wishlist = self.client.post(
            '/api/users/wishlist/',
            {'product': product.pk},
            format='json',
        )
        cart = self.client.post(
            '/api/users/cart/',
            {'product': product.pk, 'quantity': 2},
            format='json',
        )
        self.assertEqual(wishlist.status_code, 201)
        self.assertEqual(cart.status_code, 201)

        custom_request = self.client.post(
            '/api/users/custom-requests/',
            {
                'artisan': artisan.pk,
                'title': 'Custom mug set',
                'description': 'Please make two matching mugs',
                'preferred_budget': '1200.00',
                'quantity': 2,
                'occasion': 'Anniversary',
            },
            format='json',
        )
        self.assertEqual(custom_request.status_code, 201)
        custom_request_id = custom_request.data['id']

        message = self.client.post(
            f'/api/users/custom-requests/{custom_request_id}/messages/',
            {'body': 'Could you use a cobalt glaze?'},
            format='json',
        )
        self.assertEqual(message.status_code, 201)

        with patch('payments.services._client') as client_factory:
            client_factory.return_value.order.create.return_value = {
                'id': 'order_e2e_provider',
                'receipt': 'e2e-checkout',
            }
            checkout = self.client.post(
                '/api/payments/orders/',
                {},
                format='json',
                HTTP_IDEMPOTENCY_KEY='e2e-checkout-key',
            )
            self.assertEqual(checkout.status_code, 201)
            order_id = checkout.data['id']
            razorpay_order_id = checkout.data['razorpay_order_id']

            client_factory.return_value.utility.verify_payment_signature.return_value = None
            client_factory.return_value.payment.fetch.return_value = {
                'id': 'pay_e2e_provider',
                'order_id': razorpay_order_id,
                'amount': 100000,
                'currency': 'INR',
                'status': 'captured',
                'method': 'upi',
            }
            verification = self.client.post(
                '/api/payments/verify/',
                {
                    'order_id': order_id,
                    'razorpay_order_id': razorpay_order_id,
                    'razorpay_payment_id': 'pay_e2e_provider',
                    'razorpay_signature': 'mock-provider-signature',
                },
                format='json',
            )

        self.assertEqual(verification.status_code, 200)
        self.assertEqual(verification.data['order']['status'], 'PAID')
        self.assertEqual(Payment.objects.count(), 1)
        self.assertEqual(Payment.objects.first().status, Payment.Status.CAPTURED)

        buyer_history = self.client.get('/api/payments/orders/')
        buyer_detail = self.client.get(f'/api/payments/orders/{order_id}/')
        self.assertEqual(buyer_history.status_code, 200)
        self.assertEqual(buyer_detail.status_code, 200)
        self.assertEqual(buyer_detail.data['fulfilment_status'], 'PENDING')

        self.client.force_authenticate(user=artisan_user)
        order_item = OrderItem.objects.get(order_id=order_id)
        fulfilment = self.client.patch(
            (
                f'/api/payments/artisan/orders/{order_id}/'
                f'items/{order_item.pk}/fulfilment/'
            ),
            {'fulfilment_status': 'PROCESSING'},
            format='json',
        )
        self.assertEqual(fulfilment.status_code, 200)
        artisan_request_detail = self.client.patch(
            f'/api/users/custom-requests/{custom_request_id}/',
            {'status': CustomRequest.Status.ACCEPTED},
            format='json',
        )
        self.assertEqual(artisan_request_detail.status_code, 200)

        self.client.force_authenticate(user=buyer_user)
        buyer_detail_after_update = self.client.get(
            f'/api/payments/orders/{order_id}/'
        )
        self.assertEqual(
            buyer_detail_after_update.data['fulfilment_status'],
            'PROCESSING',
        )

    def test_role_permissions_and_admin_monitoring_remain_enforced(self):
        buyer_user = User.objects.create_user(
            username='permission-buyer',
            email='permission-buyer@example.com',
            password='StrongPass123!',
        )
        buyer_profile = UserProfile.objects.create(
            user=buyer_user,
            role=UserProfile.Role.BUYER,
        )
        artisan_user = User.objects.create_user(
            username='permission-artisan',
            email='permission-artisan@example.com',
            password='StrongPass123!',
        )
        UserProfile.objects.create(
            user=artisan_user,
            role=UserProfile.Role.ARTISAN,
            store_name='Permission Studio',
            location='Mumbai',
            bio='Ceramics',
            craft_specialisation='Clay',
        )
        staff_user = User.objects.create_user(
            username='permission-admin',
            email='permission-admin@example.com',
            password='StrongPass123!',
            is_staff=True,
        )

        self.client.force_authenticate(user=buyer_user)
        artisan_cart = self.client.post(
            '/api/users/cart/',
            {'product': 999999, 'quantity': 1},
            format='json',
        )
        self.assertEqual(artisan_cart.status_code, 404)

        admin_as_buyer = self.client.get('/api/admin/dashboard/')
        self.assertEqual(admin_as_buyer.status_code, 403)

        self.client.force_authenticate(user=artisan_user)
        artisan_orders = self.client.get('/api/payments/artisan/orders/')
        buyer_history = self.client.get('/api/payments/orders/')
        self.assertEqual(artisan_orders.status_code, 200)
        self.assertEqual(buyer_history.status_code, 403)

        self.client.force_authenticate(user=staff_user)
        overview = self.client.get('/api/admin/dashboard/')
        self.assertEqual(overview.status_code, 200)
        self.assertIn('refunds', overview.data['stats'])
