import hashlib
import hmac
import json
from datetime import timedelta
from decimal import Decimal
from unittest.mock import patch

import razorpay
from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.test import TestCase, override_settings
from django.utils import timezone
from rest_framework.test import APIClient

from products.models import Category, Product
from users.models import CartItem, UserProfile

from .models import (
    ArtisanRouteAccount,
    Order,
    OrderItem,
    Payment,
    Refund,
    SimulatedPayout,
    Transfer,
    WebhookEvent,
)
from .services import (
    InvalidPaymentSignature,
    PaymentConflictError,
    PaymentProviderError,
    validate_order_status_transition,
    create_checkout_order,
    create_simulated_payouts_for_order,
    create_refund,
    process_webhook_event,
    update_simulated_payout_status,
    verify_checkout_payment,
)

User = get_user_model()


@override_settings(PASSWORD_HASHERS=['django.contrib.auth.hashers.MD5PasswordHasher'])
class MarketplacePaymentTests(TestCase):
    def setUp(self):
        self.buyer = self.create_profile('buyer@example.com', UserProfile.Role.BUYER)
        self.artisan_one = self.create_profile('artisan-one@example.com', UserProfile.Role.ARTISAN)
        self.artisan_one.store_name = 'Artisan One'
        self.artisan_one.save(update_fields=['store_name'])
        self.artisan_two = self.create_profile('artisan-two@example.com', UserProfile.Role.ARTISAN)
        self.artisan_two.store_name = 'Artisan Two'
        self.artisan_two.save(update_fields=['store_name'])
        self.category = Category.objects.create(name='Handmade')

    @staticmethod
    def create_profile(email, role):
        user = User.objects.create_user(
            username=email,
            email=email,
            password='test-password-123',
        )
        return UserProfile.objects.create(user=user, role=role)

    def add_product_to_cart(self, profile, name, price, quantity, stock=10, artisan=None):
        product = Product.objects.create(
            name=name,
            description='Test product',
            price=Decimal(price),
            category=self.category,
            stock=stock,
            artisan=artisan,
        )
        CartItem.objects.create(buyer=profile, product=product, quantity=quantity)
        return product

    def make_order(self, buyer=None, amount='100.00', status=Order.Status.PENDING_PAYMENT):
        amount = Decimal(amount)
        return Order.objects.create(
            buyer=buyer or self.buyer,
            status=status,
            subtotal=amount,
            commission_amount=(amount * Decimal('0.10')).quantize(Decimal('0.01')),
            artisan_earnings=(amount * Decimal('0.90')).quantize(Decimal('0.01')),
            total_amount=amount,
            commission_rate=Decimal('10.00'),
            idempotency_key=f'order-{Order.objects.count()}',
            receipt=f'kh-test-{Order.objects.count()}',
            razorpay_order_id=f'order_provider_{Order.objects.count()}',
            expires_at=timezone.now() + timedelta(minutes=15),
        )

    def add_order_item_snapshot(self, order, artisan, gross, commission, earnings):
        return OrderItem.objects.create(
            order=order,
            artisan=artisan,
            product_name=f'{artisan.store_name} item',
            artisan_name=artisan.store_name,
            quantity=1,
            unit_price=Decimal(gross),
            gross_amount=Decimal(gross),
            commission_amount=Decimal(commission),
            artisan_earnings=Decimal(earnings),
        )

    def make_verified_paid_order_with_payouts(self):
        order = self.make_order(amount='250.00', status=Order.Status.PAID)
        Payment.objects.create(
            order=order,
            razorpay_payment_id=f'pay_paid_order_{order.pk}',
            amount=order.total_amount,
            currency=order.currency,
            status=Payment.Status.CAPTURED,
        )
        self.add_order_item_snapshot(order, self.artisan_one, '200.00', '20.00', '180.00')
        self.add_order_item_snapshot(order, self.artisan_two, '50.00', '5.00', '45.00')
        return order, create_simulated_payouts_for_order(order)

    @patch('payments.services._client')
    def test_mixed_artisan_order_snapshots_commission_and_reserves_stock(self, client_factory):
        first = self.add_product_to_cart(self.buyer, 'Wood bowl', '100.00', 2, artisan=self.artisan_one)
        second = self.add_product_to_cart(self.buyer, 'Woven basket', '50.00', 1, artisan=self.artisan_two)
        client_factory.return_value.order.create.return_value = {'id': 'order_test_1'}

        order = create_checkout_order(self.buyer, 'checkout-key-1')

        self.assertEqual(order.subtotal, Decimal('250.00'))
        self.assertEqual(order.total_amount, Decimal('250.00'))
        self.assertEqual(order.commission_rate, Decimal('10'))
        self.assertEqual(order.commission_amount, Decimal('25.00'))
        self.assertEqual(order.artisan_earnings, Decimal('225.00'))
        self.assertEqual(first.__class__.objects.get(pk=first.pk).stock, 8)
        self.assertEqual(second.__class__.objects.get(pk=second.pk).stock, 9)
        self.assertEqual(
            list(order.items.order_by('product_name').values_list(
                'product_name', 'gross_amount', 'commission_amount', 'artisan_earnings'
            )),
            [
                ('Wood bowl', Decimal('200.00'), Decimal('20.00'), Decimal('180.00')),
                ('Woven basket', Decimal('50.00'), Decimal('5.00'), Decimal('45.00')),
            ],
        )
        self.assertEqual(order.transfers.count(), 2)
        self.assertTrue(all(
            transfer.status == Transfer.Status.ROUTE_DISABLED
            for transfer in order.transfers.all()
        ))
        provider_data = client_factory.return_value.order.create.call_args.args[0]
        self.assertNotIn('transfers', provider_data)
        self.assertNotIn('expire_by', provider_data)
        self.assertEqual(provider_data['amount'], 25000)

    @patch('payments.services._client')
    def test_idempotent_checkout_does_not_create_a_second_order_or_reserve_stock_twice(self, client_factory):
        product = self.add_product_to_cart(
            self.buyer, 'Wood bowl', '20.00', 1, stock=4, artisan=self.artisan_one
        )
        client_factory.return_value.order.create.return_value = {'id': 'order_test_2'}

        first = create_checkout_order(self.buyer, 'same-checkout-key')
        second = create_checkout_order(self.buyer, 'same-checkout-key')

        self.assertEqual(first.pk, second.pk)
        self.assertEqual(Order.objects.count(), 1)
        self.assertEqual(product.__class__.objects.get(pk=product.pk).stock, 3)
        client_factory.return_value.order.create.assert_called_once()

    def test_expiring_an_unpaid_order_releases_reserved_inventory(self):
        product = self.add_product_to_cart(
            self.buyer, 'Wood bowl', '20.00', 2, stock=3, artisan=self.artisan_one
        )
        order = self.make_order()
        order.stock_reserved = True
        order.expires_at = timezone.now() - timedelta(minutes=1)
        order.save(update_fields=['stock_reserved', 'expires_at'])
        OrderItem.objects.create(
            order=order,
            product=product,
            artisan=self.artisan_one,
            product_name=product.name,
            artisan_name='Artisan One',
            quantity=2,
            unit_price=Decimal('20.00'),
            gross_amount=Decimal('40.00'),
            commission_amount=Decimal('4.00'),
            artisan_earnings=Decimal('36.00'),
        )
        Product.objects.filter(pk=product.pk).update(stock=1)

        call_command('expire_pending_orders')

        order.refresh_from_db()
        self.assertEqual(order.status, Order.Status.EXPIRED)
        self.assertFalse(order.stock_reserved)
        self.assertEqual(Product.objects.get(pk=product.pk).stock, 3)

    @override_settings(RAZORPAY_ROUTE_ENABLED=True)
    @patch('payments.services._client')
    def test_route_enabled_without_real_linked_accounts_never_sends_transfers(self, client_factory):
        self.add_product_to_cart(self.buyer, 'Wood bowl', '100.00', 1, artisan=self.artisan_one)
        client_factory.return_value.order.create.return_value = {'id': 'order_test_route'}

        order = create_checkout_order(self.buyer, 'route-checkout-key')

        transfer = order.transfers.get()
        self.assertEqual(transfer.status, Transfer.Status.ACCOUNT_NOT_CONFIGURED)
        self.assertEqual(transfer.linked_account_id, '')
        self.assertNotIn('transfers', client_factory.return_value.order.create.call_args.args[0])

    @patch('payments.services._client')
    def test_checkout_idempotency_key_rejects_a_different_cart(self, client_factory):
        first_product = self.add_product_to_cart(
            self.buyer,
            'First bowl',
            '20.00',
            1,
            artisan=self.artisan_one,
        )
        client_factory.return_value.order.create.return_value = {
            'id': 'order_provider_idempotent',
        }

        first = create_checkout_order(self.buyer, 'same-checkout-key')
        CartItem.objects.filter(buyer=self.buyer, product=first_product).delete()
        self.add_product_to_cart(
            self.buyer,
            'Different bowl',
            '30.00',
            1,
            artisan=self.artisan_two,
        )

        with self.assertRaises(PaymentConflictError):
            create_checkout_order(self.buyer, 'same-checkout-key')

        self.assertEqual(first.status, Order.Status.PENDING_PAYMENT)
        self.assertEqual(Order.objects.filter(buyer=self.buyer).count(), 1)

    @patch('payments.services._client')
    def test_provider_rejection_returns_the_specific_validation_message(self, client_factory):
        self.add_product_to_cart(
            self.buyer, 'Wood bowl', '100.00', 1, artisan=self.artisan_one
        )
        client_factory.return_value.order.create.side_effect = razorpay.errors.BadRequestError(
            'expire_by is not required and should not be sent'
        )
        client_factory.return_value.order.all.return_value = {'items': []}
        api_client = APIClient()
        api_client.force_authenticate(user=self.buyer.user)

        response = api_client.post(
            '/api/payments/orders/',
            HTTP_IDEMPOTENCY_KEY='provider-rejection-key',
        )

        self.assertEqual(response.status_code, 400)
        self.assertIn('expire_by', response.data['detail'])
        self.assertFalse(Order.objects.exists())

    @override_settings(RAZORPAY_ROUTE_ENABLED=True)
    @patch('payments.services._client')
    def test_configured_route_account_uses_only_snapshotted_net_earnings(self, client_factory):
        self.add_product_to_cart(self.buyer, 'Wood bowl', '100.00', 1, artisan=self.artisan_one)
        ArtisanRouteAccount.objects.create(
            artisan=self.artisan_one,
            account_id='acc_test_configured',
            is_enabled=True,
        )
        client_factory.return_value.order.create.return_value = {'id': 'order_test_route_enabled'}

        order = create_checkout_order(self.buyer, 'route-enabled-checkout-key')

        provider_transfer = client_factory.return_value.order.create.call_args.args[0]['transfers'][0]
        self.assertEqual(provider_transfer['account'], 'acc_test_configured')
        self.assertEqual(provider_transfer['amount'], 9000)
        self.assertEqual(order.transfers.get().amount, Decimal('90.00'))

    @patch('payments.services._client')
    def test_retries_after_uncertain_order_creation_reuse_stable_receipt(self, client_factory):
        self.add_product_to_cart(self.buyer, 'Wood bowl', '20.00', 1, artisan=self.artisan_one)
        client = client_factory.return_value

        def duplicate_receipt(order_data):
            client.order.all.return_value = {
                'items': [{
                    'id': 'order_previously_created',
                    'receipt': order_data['receipt'],
                }],
            }
            raise razorpay.errors.BadRequestError('duplicate receipt')

        client.order.create.side_effect = duplicate_receipt

        order = create_checkout_order(self.buyer, 'recover-checkout-key')

        self.assertEqual(order.razorpay_order_id, 'order_previously_created')
        self.assertEqual(client.order.create.call_args.args[0]['receipt'], order.receipt)
        client.order.all.assert_called_once_with({'receipt': order.receipt})

    @patch('payments.services._client')
    def test_payment_signature_is_verified_and_captured_amount_marks_order_paid(self, client_factory):
        order = self.make_order(amount='250.00')
        client = client_factory.return_value
        client.payment.fetch.return_value = {
            'id': 'pay_test_1',
            'order_id': order.razorpay_order_id,
            'amount': 25000,
            'currency': 'INR',
            'status': 'captured',
            'method': 'upi',
        }

        result_order, payment = verify_checkout_payment(
            self.buyer,
            order.pk,
            order.razorpay_order_id,
            'pay_test_1',
            'provider-signature',
        )

        client.utility.verify_payment_signature.assert_called_once_with({
            'razorpay_order_id': order.razorpay_order_id,
            'razorpay_payment_id': 'pay_test_1',
            'razorpay_signature': 'provider-signature',
        })
        self.assertEqual(result_order.status, Order.Status.PAID)
        self.assertEqual(payment.status, Payment.Status.CAPTURED)

    @patch('payments.services._client')
    def test_payment_with_mismatched_razorpay_order_id_is_rejected(self, client_factory):
        order = self.make_order()

        with self.assertRaises(PaymentConflictError):
            verify_checkout_payment(
                self.buyer,
                order.pk,
                'order_from_another_checkout',
                'pay_test_1',
                'provider-signature',
            )

        client_factory.return_value.utility.verify_payment_signature.assert_not_called()
        client_factory.return_value.payment.fetch.assert_not_called()
        self.assertFalse(Payment.objects.exists())
        self.assertEqual(order.status, Order.Status.PENDING_PAYMENT)

    @patch('payments.services._client')
    def test_invalid_payment_signature_is_rejected(self, client_factory):
        order = self.make_order()
        self.add_order_item_snapshot(order, self.artisan_one, '100.00', '10.00', '90.00')
        client_factory.return_value.utility.verify_payment_signature.side_effect = (
            razorpay.errors.SignatureVerificationError('invalid')
        )

        with self.assertRaises(InvalidPaymentSignature):
            verify_checkout_payment(
                self.buyer,
                order.pk,
                order.razorpay_order_id,
                'pay_invalid',
                'bad-signature',
            )

        self.assertFalse(Payment.objects.exists())
        self.assertFalse(SimulatedPayout.objects.exists())
        self.assertEqual(order.status, Order.Status.PENDING_PAYMENT)

    @patch('payments.services._client')
    def test_verification_api_requires_matching_razorpay_order_id(self, client_factory):
        order = self.make_order()
        client_factory.return_value.payment.fetch.return_value = {
            'id': 'pay_api_verify',
            'order_id': order.razorpay_order_id,
            'amount': 10000,
            'currency': 'INR',
            'status': 'captured',
            'method': 'upi',
        }
        client = APIClient()
        client.force_authenticate(user=self.buyer.user)

        response = client.post('/api/payments/verify/', {
            'order_id': order.pk,
            'razorpay_order_id': order.razorpay_order_id,
            'razorpay_payment_id': 'pay_api_verify',
            'razorpay_signature': 'provider-signature',
        }, format='json')

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data['order']['status'], Order.Status.PAID)

        mismatch_response = client.post('/api/payments/verify/', {
            'order_id': order.pk,
            'razorpay_order_id': 'order_from_another_checkout',
            'razorpay_payment_id': 'pay_api_verify',
            'razorpay_signature': 'provider-signature',
        }, format='json')

        self.assertEqual(mismatch_response.status_code, 409)

    @override_settings(MARKETPLACE_COMMISSION_PERCENT=Decimal('50.00'))
    @patch('payments.services._client')
    def test_verified_mixed_artisan_order_creates_idempotent_snapshot_payouts(self, client_factory):
        order = self.make_order(amount='250.00')
        self.add_order_item_snapshot(order, self.artisan_one, '200.00', '20.00', '180.00')
        self.add_order_item_snapshot(order, self.artisan_two, '50.00', '5.00', '45.00')
        client_factory.return_value.payment.fetch.return_value = {
            'id': 'pay_mixed_artisan_payout',
            'order_id': order.razorpay_order_id,
            'amount': 25000,
            'currency': 'INR',
            'status': 'captured',
            'method': 'upi',
        }

        verify_checkout_payment(
            self.buyer,
            order.pk,
            order.razorpay_order_id,
            'pay_mixed_artisan_payout',
            'provider-signature',
        )
        verify_checkout_payment(
            self.buyer,
            order.pk,
            order.razorpay_order_id,
            'pay_mixed_artisan_payout',
            'provider-signature',
        )

        payouts = list(SimulatedPayout.objects.filter(order=order).order_by('artisan_id'))
        self.assertEqual(len(payouts), 2)
        self.assertEqual(
            [(payout.gross_amount, payout.commission_amount, payout.amount) for payout in payouts],
            [
                (Decimal('200.00'), Decimal('20.00'), Decimal('180.00')),
                (Decimal('50.00'), Decimal('5.00'), Decimal('45.00')),
            ],
        )
        self.assertTrue(all(payout.status == SimulatedPayout.Status.PENDING for payout in payouts))
        self.assertEqual(sum((payout.commission_amount for payout in payouts), Decimal('0.00')), Decimal('25.00'))
        self.assertEqual(sum((payout.amount for payout in payouts), Decimal('0.00')), Decimal('225.00'))

    def test_simulated_payout_creation_requires_a_matching_captured_payment(self):
        order = self.make_order(amount='100.00', status=Order.Status.PAID)
        self.add_order_item_snapshot(order, self.artisan_one, '100.00', '10.00', '90.00')

        with self.assertRaises(PaymentConflictError):
            create_simulated_payouts_for_order(order)

        self.assertFalse(SimulatedPayout.objects.exists())

    @patch('payments.services._client')
    def test_captured_payment_with_missing_artisan_attribution_goes_to_review(self, client_factory):
        order = self.make_order(amount='100.00')
        item = self.add_order_item_snapshot(
            order, self.artisan_one, '100.00', '10.00', '90.00'
        )
        OrderItem.objects.filter(pk=item.pk).update(artisan=None)
        client_factory.return_value.payment.fetch.return_value = {
            'id': 'pay_missing_artisan',
            'order_id': order.razorpay_order_id,
            'amount': 10000,
            'currency': 'INR',
            'status': 'captured',
            'method': 'upi',
        }

        result_order, payment = verify_checkout_payment(
            self.buyer,
            order.pk,
            order.razorpay_order_id,
            'pay_missing_artisan',
            'provider-signature',
        )

        self.assertEqual(payment.status, Payment.Status.CAPTURED)
        self.assertEqual(result_order.status, Order.Status.PAYMENT_REVIEW)
        self.assertFalse(SimulatedPayout.objects.exists())

    def test_artisan_payout_history_is_scoped_to_the_authenticated_artisan(self):
        order, payouts = self.make_verified_paid_order_with_payouts()
        payouts_by_artisan = {payout.artisan_id: payout for payout in payouts}
        client = APIClient()

        client.force_authenticate(user=self.artisan_one.user)
        first_response = client.get('/api/payments/artisan/payouts/')
        self.assertEqual(first_response.status_code, 200)
        self.assertEqual(
            [row['id'] for row in first_response.data],
            [payouts_by_artisan[self.artisan_one.pk].pk],
        )
        self.assertEqual(first_response.data[0]['order_reference'], order.receipt)
        self.assertEqual(first_response.data[0]['commission_amount'], '20.00')
        self.assertEqual(first_response.data[0]['earnings'], '180.00')
        self.assertEqual(first_response.data[0]['payout_amount'], '180.00')
        self.assertEqual(first_response.data[0]['artisan_name'], 'Artisan One')
        self.assertEqual(first_response.data[0]['status'], SimulatedPayout.Status.PENDING)

        client.force_authenticate(user=self.artisan_two.user)
        second_response = client.get('/api/payments/artisan/payouts/')
        self.assertEqual(second_response.status_code, 200)
        self.assertEqual(
            [row['id'] for row in second_response.data],
            [payouts_by_artisan[self.artisan_two.pk].pk],
        )

        client.force_authenticate(user=self.buyer.user)
        buyer_response = client.get('/api/payments/artisan/payouts/')
        self.assertEqual(buyer_response.status_code, 403)

    def test_only_admin_can_update_payout_and_invalid_transitions_are_rejected(self):
        _, payouts = self.make_verified_paid_order_with_payouts()
        payout = payouts[0]
        client = APIClient()

        client.force_authenticate(user=self.artisan_one.user)
        artisan_list_response = client.get('/api/payments/admin/payouts/')
        self.assertEqual(artisan_list_response.status_code, 403)
        artisan_response = client.patch(
            f'/api/payments/admin/payouts/{payout.pk}/',
            {'status': SimulatedPayout.Status.SIMULATED_PAID},
            format='json',
        )
        self.assertEqual(artisan_response.status_code, 403)

        admin = User.objects.create_superuser(
            username='payout-admin',
            email='payout-admin@example.com',
            password='test-password-123',
        )
        client.force_authenticate(user=admin)
        admin_list_response = client.get('/api/payments/admin/payouts/')
        self.assertEqual(admin_list_response.status_code, 200)
        self.assertEqual(len(admin_list_response.data), 2)
        invalid_status = client.patch(
            f'/api/payments/admin/payouts/{payout.pk}/',
            {'status': 'ROUTE_SETTLED'},
            format='json',
        )
        self.assertEqual(invalid_status.status_code, 400)
        invalid_transition = client.patch(
            f'/api/payments/admin/payouts/{payout.pk}/',
            {'status': SimulatedPayout.Status.SIMULATED_PAID},
            format='json',
        )
        self.assertEqual(invalid_transition.status_code, 409)
        self.assertEqual(SimulatedPayout.objects.get(pk=payout.pk).status, SimulatedPayout.Status.PENDING)

        eligible = client.patch(
            f'/api/payments/admin/payouts/{payout.pk}/',
            {'status': SimulatedPayout.Status.ELIGIBLE},
            format='json',
        )
        self.assertEqual(eligible.status_code, 200)
        repeated_eligible = client.patch(
            f'/api/payments/admin/payouts/{payout.pk}/',
            {'status': SimulatedPayout.Status.ELIGIBLE},
            format='json',
        )
        self.assertEqual(repeated_eligible.status_code, 200)

        processing = client.patch(
            f'/api/payments/admin/payouts/{payout.pk}/',
            {'status': SimulatedPayout.Status.PROCESSING},
            format='json',
        )
        self.assertEqual(processing.status_code, 200)
        failed = client.patch(
            f'/api/payments/admin/payouts/{payout.pk}/',
            {'status': SimulatedPayout.Status.FAILED},
            format='json',
        )
        self.assertEqual(failed.status_code, 200)
        retry = client.patch(
            f'/api/payments/admin/payouts/{payout.pk}/',
            {'status': SimulatedPayout.Status.ELIGIBLE},
            format='json',
        )
        self.assertEqual(retry.status_code, 200)
        client.patch(
            f'/api/payments/admin/payouts/{payout.pk}/',
            {'status': SimulatedPayout.Status.PROCESSING},
            format='json',
        )
        simulated_paid = client.patch(
            f'/api/payments/admin/payouts/{payout.pk}/',
            {'status': SimulatedPayout.Status.SIMULATED_PAID},
            format='json',
        )
        self.assertEqual(simulated_paid.status_code, 200)
        self.assertIsNotNone(
            SimulatedPayout.objects.get(pk=payout.pk).simulated_paid_at
        )
        repeated_paid = client.patch(
            f'/api/payments/admin/payouts/{payout.pk}/',
            {'status': SimulatedPayout.Status.SIMULATED_PAID},
            format='json',
        )
        self.assertEqual(repeated_paid.status_code, 200)

    @override_settings(RAZORPAY_WEBHOOK_SECRET='webhook-test-secret')
    def test_signed_webhook_updates_payment_and_duplicate_event_is_idempotent(self):
        order = self.make_order(amount='250.00')
        payload = {
            'event': 'payment.captured',
            'payload': {
                'payment': {
                    'entity': {
                        'id': 'pay_webhook_1',
                        'order_id': order.razorpay_order_id,
                        'amount': 25000,
                        'currency': 'INR',
                        'status': 'captured',
                        'method': 'upi',
                    },
                },
            },
        }
        raw_body = json.dumps(payload).encode('utf-8')
        signature = hmac.new(
            b'webhook-test-secret',
            raw_body,
            hashlib.sha256,
        ).hexdigest()
        client = APIClient()

        first = client.generic(
            'POST',
            '/api/payments/webhook/',
            data=raw_body,
            content_type='application/json',
            HTTP_X_RAZORPAY_EVENT_ID='evt_test_1',
            HTTP_X_RAZORPAY_SIGNATURE=signature,
        )
        duplicate = client.generic(
            'POST',
            '/api/payments/webhook/',
            data=raw_body,
            content_type='application/json',
            HTTP_X_RAZORPAY_EVENT_ID='evt_test_1',
            HTTP_X_RAZORPAY_SIGNATURE=signature,
        )

        order.refresh_from_db()
        self.assertEqual(first.status_code, 200)
        self.assertEqual(duplicate.status_code, 200)
        self.assertEqual(duplicate.data['status'], 'duplicate')
        self.assertEqual(order.status, Order.Status.PAID)
        self.assertEqual(Payment.objects.filter(razorpay_payment_id='pay_webhook_1').count(), 1)
        self.assertEqual(WebhookEvent.objects.count(), 1)

    @override_settings(RAZORPAY_WEBHOOK_SECRET='webhook-test-secret')
    def test_failed_payment_webhook_records_failure_without_changing_order_to_paid(self):
        order = self.make_order(amount='100.00')
        payload = {
            'event': 'payment.failed',
            'payload': {
                'payment': {
                    'entity': {
                        'id': 'pay_failed_webhook',
                        'order_id': order.razorpay_order_id,
                        'amount': 10000,
                        'currency': 'INR',
                        'status': 'failed',
                        'method': 'card',
                    },
                },
            },
        }
        body = json.dumps(payload).encode('utf-8')
        signature = hmac.new(
            b'webhook-test-secret',
            body,
            hashlib.sha256,
        ).hexdigest()

        response = APIClient().generic(
            'POST',
            '/api/payments/webhook/',
            data=body,
            content_type='application/json',
            HTTP_X_RAZORPAY_EVENT_ID='evt_payment_failed',
            HTTP_X_RAZORPAY_SIGNATURE=signature,
        )

        order.refresh_from_db()
        self.assertEqual(response.status_code, 200)
        self.assertEqual(order.status, Order.Status.PENDING_PAYMENT)
        payment = Payment.objects.get(razorpay_payment_id='pay_failed_webhook')
        self.assertEqual(payment.status, Payment.Status.FAILED)
        self.assertEqual(payment.order_id, order.pk)

    @override_settings(RAZORPAY_WEBHOOK_SECRET='webhook-test-secret')
    def test_malformed_payment_webhook_is_rejected_without_recording_event(self):
        payload = {
            'event': 'payment.captured',
            'payload': {
                'payment': {
                    'entity': {
                        'order_id': 'missing-payment-id',
                        'amount': 10000,
                        'currency': 'INR',
                        'status': 'captured',
                    },
                },
            },
        }
        body = json.dumps(payload).encode('utf-8')
        signature = hmac.new(
            b'webhook-test-secret',
            body,
            hashlib.sha256,
        ).hexdigest()

        response = APIClient().generic(
            'POST',
            '/api/payments/webhook/',
            data=body,
            content_type='application/json',
            HTTP_X_RAZORPAY_EVENT_ID='evt_malformed_payment',
            HTTP_X_RAZORPAY_SIGNATURE=signature,
        )

        self.assertEqual(response.status_code, 400)
        self.assertFalse(WebhookEvent.objects.filter(event_id='evt_malformed_payment').exists())

    def test_order_status_transition_validation_accepts_valid_sequence_and_rejects_regression(self):
        order = self.make_order(status=Order.Status.PENDING_PAYMENT)

        validate_order_status_transition(order, Order.Status.PAID)
        order.status = Order.Status.PAID
        validate_order_status_transition(order, Order.Status.PARTIALLY_REFUNDED)

        with self.assertRaises(PaymentConflictError):
            validate_order_status_transition(order, Order.Status.PENDING_PAYMENT)

    @override_settings(RAZORPAY_WEBHOOK_SECRET='webhook-test-secret')
    def test_captured_webhook_with_mismatched_amount_sets_payment_review_and_keeps_capture(self):
        order = self.make_order(amount='100.00')
        payload = {
            'event': 'payment.captured',
            'payload': {
                'payment': {
                    'entity': {
                        'id': 'pay_mismatched_amount',
                        'order_id': order.razorpay_order_id,
                        'amount': 9900,
                        'currency': 'INR',
                        'status': 'captured',
                    },
                },
            },
        }
        body = json.dumps(payload).encode('utf-8')
        signature = hmac.new(
            b'webhook-test-secret',
            body,
            hashlib.sha256,
        ).hexdigest()

        response = APIClient().generic(
            'POST',
            '/api/payments/webhook/',
            data=body,
            content_type='application/json',
            HTTP_X_RAZORPAY_EVENT_ID='evt_mismatched_amount',
            HTTP_X_RAZORPAY_SIGNATURE=signature,
        )

        order.refresh_from_db()
        payment = Payment.objects.get(razorpay_payment_id='pay_mismatched_amount')
        self.assertEqual(response.status_code, 200)
        self.assertEqual(order.status, Order.Status.PAYMENT_REVIEW)
        self.assertEqual(payment.status, Payment.Status.CAPTURED)
        self.assertEqual(payment.amount, Decimal('99.00'))

    @override_settings(RAZORPAY_WEBHOOK_SECRET='webhook-test-secret')
    def test_payment_webhook_for_unknown_order_is_safely_ignored(self):
        payload = {
            'event': 'payment.captured',
            'payload': {
                'payment': {
                    'entity': {
                        'id': 'pay_unknown_order',
                        'order_id': 'order_not_in_marketplace',
                        'amount': 10000,
                        'currency': 'INR',
                        'status': 'captured',
                    },
                },
            },
        }
        body = json.dumps(payload).encode('utf-8')
        signature = hmac.new(
            b'webhook-test-secret',
            body,
            hashlib.sha256,
        ).hexdigest()

        response = APIClient().generic(
            'POST',
            '/api/payments/webhook/',
            data=body,
            content_type='application/json',
            HTTP_X_RAZORPAY_EVENT_ID='evt_unknown_order',
            HTTP_X_RAZORPAY_SIGNATURE=signature,
        )

        self.assertEqual(response.status_code, 200)
        self.assertFalse(Payment.objects.filter(razorpay_payment_id='pay_unknown_order').exists())
        self.assertTrue(
            WebhookEvent.objects.filter(event_id='evt_unknown_order').exists()
        )

    @override_settings(RAZORPAY_WEBHOOK_SECRET='webhook-test-secret')
    def test_unknown_webhook_event_is_accepted_without_payment_changes(self):
        payload = {'event': 'order.paid', 'payload': {}}
        body = json.dumps(payload).encode('utf-8')
        signature = hmac.new(
            b'webhook-test-secret',
            body,
            hashlib.sha256,
        ).hexdigest()

        response = APIClient().generic(
            'POST',
            '/api/payments/webhook/',
            data=body,
            content_type='application/json',
            HTTP_X_RAZORPAY_EVENT_ID='evt_unknown_event',
            HTTP_X_RAZORPAY_SIGNATURE=signature,
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data['status'], 'accepted')
        self.assertFalse(Payment.objects.exists())
        self.assertTrue(
            WebhookEvent.objects.filter(event_id='evt_unknown_event').exists()
        )

    @override_settings(RAZORPAY_WEBHOOK_SECRET='webhook-test-secret')
    def test_webhook_payment_id_cannot_be_reassociated_with_another_order(self):
        first_order = self.make_order(amount='100.00')
        second_order = self.make_order(amount='100.00')
        existing_payment = Payment.objects.create(
            order=first_order,
            razorpay_payment_id='pay_existing',
            amount=Decimal('100.00'),
            currency='INR',
            status=Payment.Status.CREATED,
        )
        payload = {
            'event': 'payment.captured',
            'payload': {
                'payment': {
                    'entity': {
                        'id': 'pay_existing',
                        'order_id': second_order.razorpay_order_id,
                        'amount': 10000,
                        'currency': 'INR',
                        'status': 'captured',
                    },
                },
            },
        }
        body = json.dumps(payload).encode('utf-8')
        signature = hmac.new(
            b'webhook-test-secret',
            body,
            hashlib.sha256,
        ).hexdigest()

        response = APIClient().generic(
            'POST',
            '/api/payments/webhook/',
            data=body,
            content_type='application/json',
            HTTP_X_RAZORPAY_EVENT_ID='evt_cross_order',
            HTTP_X_RAZORPAY_SIGNATURE=signature,
        )

        existing_payment.refresh_from_db()
        self.assertEqual(response.status_code, 409)
        self.assertEqual(existing_payment.order_id, first_order.pk)
        self.assertFalse(
            WebhookEvent.objects.filter(event_id='evt_cross_order').exists()
        )

    @override_settings(RAZORPAY_WEBHOOK_SECRET='webhook-test-secret')
    def test_transfer_webhook_tracks_settlement_and_ignores_late_created_event(self):
        order = self.make_order(amount='100.00')
        transfer = Transfer.objects.create(
            order=order,
            artisan=self.artisan_one,
            gross_amount=Decimal('100.00'),
            commission_amount=Decimal('10.00'),
            amount=Decimal('90.00'),
            linked_account_id='acc_test_configured',
            status=Transfer.Status.PENDING,
        )
        client = APIClient()

        def signed_post(event_id, payload):
            body = json.dumps(payload).encode('utf-8')
            signature = hmac.new(b'webhook-test-secret', body, hashlib.sha256).hexdigest()
            return client.generic(
                'POST',
                '/api/payments/webhook/',
                data=body,
                content_type='application/json',
                HTTP_X_RAZORPAY_EVENT_ID=event_id,
                HTTP_X_RAZORPAY_SIGNATURE=signature,
            )

        settlement_response = signed_post('evt_settlement_first', {
            'event': 'settlement.processed',
            'payload': {
                'settlement': {
                    'entity': {
                        'id': 'setl_test_1',
                        'status': 'processed',
                        'amount': 9000,
                    },
                },
            },
        })
        transfer_response = signed_post('evt_transfer_first', {
            'event': 'transfer.processed',
            'payload': {
                'transfer': {
                    'entity': {
                        'id': 'tr_test_1',
                        'source': order.razorpay_order_id,
                        'recipient': 'acc_test_configured',
                        'status': 'processed',
                        'recipient_settlement_id': 'setl_test_1',
                    },
                },
            },
        })
        payment_response = signed_post('evt_payment_second', {
            'event': 'payment.captured',
            'payload': {
                'payment': {
                    'entity': {
                        'id': 'pay_late_event',
                        'order_id': order.razorpay_order_id,
                        'amount': 10000,
                        'currency': 'INR',
                        'status': 'captured',
                    },
                },
            },
        })
        delayed_created_event = signed_post('evt_transfer_created_late', {
            'event': 'transfer.created',
            'payload': {
                'transfer': {
                    'entity': {
                        'id': 'tr_test_1',
                        'source': order.razorpay_order_id,
                        'recipient': 'acc_test_configured',
                        'status': 'created',
                    },
                },
            },
        })

        transfer.refresh_from_db()
        self.assertEqual(transfer_response.status_code, 200)
        self.assertEqual(payment_response.status_code, 200)
        self.assertEqual(delayed_created_event.status_code, 200)
        self.assertEqual(settlement_response.status_code, 200)
        self.assertEqual(transfer.status, Transfer.Status.SETTLED)
        self.assertEqual(transfer.razorpay_transfer_id, 'tr_test_1')
        self.assertEqual(transfer.settlement_id, 'setl_test_1')
        self.assertIsNotNone(WebhookEvent.objects.get(event_id='evt_settlement_first').processed_at)

    @override_settings(RAZORPAY_WEBHOOK_SECRET='webhook-test-secret')
    def test_late_payment_failure_event_does_not_downgrade_captured_order(self):
        order = self.make_order(amount='100.00')
        client = APIClient()

        def signed_post(event_id, event_type, status_value):
            payload = {
                'event': event_type,
                'payload': {
                    'payment': {
                        'entity': {
                            'id': 'pay_out_of_order',
                            'order_id': order.razorpay_order_id,
                            'amount': 10000,
                            'currency': 'INR',
                            'status': status_value,
                        },
                    },
                },
            }
            body = json.dumps(payload).encode('utf-8')
            signature = hmac.new(b'webhook-test-secret', body, hashlib.sha256).hexdigest()
            return client.generic(
                'POST',
                '/api/payments/webhook/',
                data=body,
                content_type='application/json',
                HTTP_X_RAZORPAY_EVENT_ID=event_id,
                HTTP_X_RAZORPAY_SIGNATURE=signature,
            )

        captured = signed_post('evt_payment_captured_first', 'payment.captured', 'captured')
        delayed_failed = signed_post('evt_payment_failed_late', 'payment.failed', 'failed')

        order.refresh_from_db()
        self.assertEqual(captured.status_code, 200)
        self.assertEqual(delayed_failed.status_code, 200)
        self.assertEqual(order.status, Order.Status.PAID)
        self.assertEqual(Payment.objects.get(razorpay_payment_id='pay_out_of_order').status, Payment.Status.CAPTURED)

    @override_settings(RAZORPAY_WEBHOOK_SECRET='webhook-test-secret')
    def test_late_capture_for_expired_order_stays_in_payment_review(self):
        order = self.make_order(amount='100.00', status=Order.Status.EXPIRED)
        client = APIClient()

        def signed_post(event_id):
            payload = {
                'event': 'payment.captured',
                'payload': {
                    'payment': {
                        'entity': {
                            'id': 'pay_after_expiry',
                            'order_id': order.razorpay_order_id,
                            'amount': 10000,
                            'currency': 'INR',
                            'status': 'captured',
                        },
                    },
                },
            }
            body = json.dumps(payload).encode('utf-8')
            signature = hmac.new(b'webhook-test-secret', body, hashlib.sha256).hexdigest()
            return client.generic(
                'POST',
                '/api/payments/webhook/',
                data=body,
                content_type='application/json',
                HTTP_X_RAZORPAY_EVENT_ID=event_id,
                HTTP_X_RAZORPAY_SIGNATURE=signature,
            )

        first = signed_post('evt_after_expiry_1')
        duplicate_capture = signed_post('evt_after_expiry_2')

        order.refresh_from_db()
        self.assertEqual(first.status_code, 200)
        self.assertEqual(duplicate_capture.status_code, 200)
        self.assertEqual(order.status, Order.Status.PAYMENT_REVIEW)

    @override_settings(RAZORPAY_WEBHOOK_SECRET='webhook-test-secret')
    def test_invalid_webhook_signature_is_rejected_without_recording_event(self):
        client = APIClient()

        response = client.generic(
            'POST',
            '/api/payments/webhook/',
            data=b'{"event":"payment.captured"}',
            content_type='application/json',
            HTTP_X_RAZORPAY_EVENT_ID='evt_invalid',
            HTTP_X_RAZORPAY_SIGNATURE='invalid',
        )

        self.assertEqual(response.status_code, 400)
        self.assertFalse(WebhookEvent.objects.exists())

    @patch('payments.services._client')
    def test_partial_refund_is_idempotent_without_route_transfers(self, client_factory):
        order = self.make_order(amount='100.00', status=Order.Status.PAID)
        payment = Payment.objects.create(
            order=order,
            razorpay_payment_id='pay_refund_1',
            amount=order.total_amount,
            status=Payment.Status.CAPTURED,
        )
        client_factory.return_value.payment.refund.return_value = {
            'id': 'rfnd_test_1',
            'status': 'processed',
        }

        refund = create_refund(
            order,
            payment,
            Decimal('25.00'),
            'refund-key-1',
            self.buyer.user,
            'Partial order refund',
        )
        duplicate = create_refund(
            order,
            payment,
            Decimal('25.00'),
            'refund-key-1',
            self.buyer.user,
            'Partial order refund',
        )

        order.refresh_from_db()
        self.assertEqual(refund.pk, duplicate.pk)
        self.assertEqual(refund.status, Refund.Status.PROCESSED)
        self.assertEqual(order.status, Order.Status.PARTIALLY_REFUNDED)
        client_factory.return_value.payment.refund.assert_called_once()

    @patch('payments.services._client')
    def test_pending_refund_can_retry_with_uncertain_provider_outcome(self, client_factory):
        order = self.make_order(amount='100.00', status=Order.Status.PAID)
        payment = Payment.objects.create(
            order=order,
            razorpay_payment_id='pay_refund_uncertain',
            amount=order.total_amount,
            status=Payment.Status.CAPTURED,
        )
        client_factory.return_value.payment.refund.side_effect = [
            PaymentProviderError('Provider outcome is uncertain'),
            {'id': 'rfnd_uncertain_retry', 'status': 'processed'},
        ]

        with self.assertRaises(PaymentProviderError):
            create_refund(
                order,
                payment,
                Decimal('25.00'),
                'refund-uncertain-key',
                self.buyer.user,
                'Retriable refund',
            )

        retry = create_refund(
            order,
            payment,
            Decimal('25.00'),
            'refund-uncertain-key',
            self.buyer.user,
            'Retriable refund',
        )

        order.refresh_from_db()
        self.assertEqual(retry.status, Refund.Status.PROCESSED)
        self.assertEqual(retry.razorpay_refund_id, 'rfnd_uncertain_retry')
        self.assertEqual(order.status, Order.Status.PARTIALLY_REFUNDED)
        self.assertEqual(Refund.objects.count(), 1)
        call_kwargs = client_factory.return_value.payment.refund.call_args_list[-1].kwargs
        self.assertEqual(
            call_kwargs['headers']['X-Razorpay-Idempotency'],
            'refund-uncertain-key',
        )

    @patch('payments.services._client')
    def test_refund_idempotency_key_rejects_payload_mismatch(self, client_factory):
        order = self.make_order(amount='100.00', status=Order.Status.PAID)
        payment = Payment.objects.create(
            order=order,
            razorpay_payment_id='pay_refund_payload',
            amount=order.total_amount,
            status=Payment.Status.CAPTURED,
        )
        client_factory.return_value.payment.refund.return_value = {
            'id': 'rfnd_payload_key',
            'status': 'processed',
        }

        create_refund(
            order,
            payment,
            Decimal('25.00'),
            'refund-payload-key',
            self.buyer.user,
            'Original reason',
        )

        with self.assertRaises(PaymentConflictError):
            create_refund(
                order,
                payment,
                Decimal('30.00'),
                'refund-payload-key',
                self.buyer.user,
                'Changed reason',
            )

        self.assertEqual(Refund.objects.count(), 1)
        client_factory.return_value.payment.refund.assert_called_once()

    @override_settings(RAZORPAY_WEBHOOK_SECRET='webhook-test-secret')
    def test_malformed_refund_entity_is_rejected_without_recording_event(self):
        payload = {
            'event': 'refund.processed',
            'payload': {
                'refund': {
                    'entity': ['not', 'an', 'object'],
                },
            },
        }
        body = json.dumps(payload).encode('utf-8')
        signature = hmac.new(
            b'webhook-test-secret',
            body,
            hashlib.sha256,
        ).hexdigest()

        response = APIClient().generic(
            'POST',
            '/api/payments/webhook/',
            data=body,
            content_type='application/json',
            HTTP_X_RAZORPAY_EVENT_ID='evt_malformed_refund',
            HTTP_X_RAZORPAY_SIGNATURE=signature,
        )

        self.assertEqual(response.status_code, 400)
        self.assertFalse(
            WebhookEvent.objects.filter(event_id='evt_malformed_refund').exists()
        )

    @override_settings(RAZORPAY_WEBHOOK_SECRET='webhook-test-secret')
    def test_malformed_payment_currency_is_rejected_without_recording_event(self):
        order = self.make_order(amount='100.00')
        payload = {
            'event': 'payment.captured',
            'payload': {
                'payment': {
                    'entity': {
                        'id': 'pay_bad_currency',
                        'order_id': order.razorpay_order_id,
                        'amount': 10000,
                        'currency': None,
                        'status': 'captured',
                    },
                },
            },
        }
        body = json.dumps(payload).encode('utf-8')
        signature = hmac.new(
            b'webhook-test-secret',
            body,
            hashlib.sha256,
        ).hexdigest()

        response = APIClient().generic(
            'POST',
            '/api/payments/webhook/',
            data=body,
            content_type='application/json',
            HTTP_X_RAZORPAY_EVENT_ID='evt_bad_currency',
            HTTP_X_RAZORPAY_SIGNATURE=signature,
        )

        self.assertEqual(response.status_code, 400)
        self.assertFalse(Payment.objects.filter(razorpay_payment_id='pay_bad_currency').exists())
        self.assertFalse(
            WebhookEvent.objects.filter(event_id='evt_bad_currency').exists()
        )

    @patch('payments.services._client')
    def test_partial_refund_of_route_order_is_blocked_for_manual_transfer_review(self, client_factory):
        order = self.make_order(amount='100.00', status=Order.Status.PAID)
        payment = Payment.objects.create(
            order=order,
            razorpay_payment_id='pay_route_refund',
            amount=order.total_amount,
            status=Payment.Status.CAPTURED,
        )
        Transfer.objects.create(
            order=order,
            artisan=self.artisan_one,
            gross_amount=Decimal('100.00'),
            commission_amount=Decimal('10.00'),
            amount=Decimal('90.00'),
            linked_account_id='acc_test_configured',
            status=Transfer.Status.PROCESSED,
        )

        with self.assertRaises(PaymentConflictError):
            create_refund(
                order,
                payment,
                Decimal('25.00'),
                'route-partial-refund-key',
                self.buyer.user,
            )

        self.assertFalse(Refund.objects.exists())
        client_factory.return_value.payment.refund.assert_not_called()

    @patch('payments.services._client')
    def test_full_route_refund_requests_transfer_reversal(self, client_factory):
        order = self.make_order(amount='100.00', status=Order.Status.PAID)
        payment = Payment.objects.create(
            order=order,
            razorpay_payment_id='pay_route_full_refund',
            amount=order.total_amount,
            status=Payment.Status.CAPTURED,
        )
        Transfer.objects.create(
            order=order,
            artisan=self.artisan_one,
            gross_amount=Decimal('100.00'),
            commission_amount=Decimal('10.00'),
            amount=Decimal('90.00'),
            linked_account_id='acc_test_configured',
            status=Transfer.Status.PROCESSED,
        )
        client_factory.return_value.payment.refund.return_value = {
            'id': 'rfnd_route_full',
            'status': 'processed',
        }

        refund = create_refund(
            order,
            payment,
            Decimal('100.00'),
            'route-full-refund-key',
            self.buyer.user,
        )

        self.assertTrue(refund.reverse_all)
        self.assertTrue(client_factory.return_value.payment.refund.call_args.args[1]['reverse_all'])

    @patch('payments.services._client')
    def test_refund_api_requires_staff_access(self, client_factory):
        order = self.make_order(amount='100.00', status=Order.Status.PAID)
        Payment.objects.create(
            order=order,
            razorpay_payment_id='pay_refund_permission',
            amount=order.total_amount,
            status=Payment.Status.CAPTURED,
        )
        client = APIClient()
        client.force_authenticate(user=self.buyer.user)

        response = client.post(
            f'/api/payments/orders/{order.pk}/refunds/',
            {'amount': '25.00'},
            format='json',
            HTTP_IDEMPOTENCY_KEY='refund-permission-key',
        )

        self.assertEqual(response.status_code, 403)
        client_factory.return_value.payment.refund.assert_not_called()

    @patch('payments.services._client')
    def test_refund_api_rejects_missing_idempotency_key(self, client_factory):
        staff = User.objects.create_user(
            username='refund-admin',
            email='refund-admin@example.com',
            password='test-password-123',
            is_staff=True,
        )
        order = self.make_order(amount='100.00', status=Order.Status.PAID)
        Payment.objects.create(
            order=order,
            razorpay_payment_id='pay_refund_no_key',
            amount=order.total_amount,
            status=Payment.Status.CAPTURED,
        )
        client = APIClient()
        client.force_authenticate(user=staff)

        response = client.post(
            f'/api/payments/orders/{order.pk}/refunds/',
            {'amount': '25.00'},
            format='json',
        )

        self.assertEqual(response.status_code, 400)
        self.assertFalse(Refund.objects.exists())
        client_factory.return_value.payment.refund.assert_not_called()

    @patch('payments.services._client')
    def test_refund_api_rejects_uncaptured_order(self, client_factory):
        staff = User.objects.create_user(
            username='refund-admin-uncaptured',
            email='refund-admin-uncaptured@example.com',
            password='test-password-123',
            is_staff=True,
        )
        order = self.make_order(amount='100.00', status=Order.Status.PAID)
        client = APIClient()
        client.force_authenticate(user=staff)

        response = client.post(
            f'/api/payments/orders/{order.pk}/refunds/',
            {'amount': '25.00'},
            format='json',
            HTTP_IDEMPOTENCY_KEY='refund-uncaptured-key',
        )

        self.assertEqual(response.status_code, 409)
        self.assertFalse(Refund.objects.exists())
        client_factory.return_value.payment.refund.assert_not_called()

    @patch('payments.services._client')
    def test_refund_api_rejects_amount_above_remaining_balance(self, client_factory):
        staff = User.objects.create_user(
            username='refund-admin-balance',
            email='refund-admin-balance@example.com',
            password='test-password-123',
            is_staff=True,
        )
        order = self.make_order(amount='100.00', status=Order.Status.PAID)
        payment = Payment.objects.create(
            order=order,
            razorpay_payment_id='pay_refund_balance',
            amount=order.total_amount,
            status=Payment.Status.CAPTURED,
        )
        Refund.objects.create(
            order=order,
            payment=payment,
            amount=Decimal('80.00'),
            idempotency_key='existing-refund-key',
            status=Refund.Status.PROCESSED,
        )
        client = APIClient()
        client.force_authenticate(user=staff)

        response = client.post(
            f'/api/payments/orders/{order.pk}/refunds/',
            {'amount': '25.00'},
            format='json',
            HTTP_IDEMPOTENCY_KEY='refund-overbalance-key',
        )

        self.assertEqual(response.status_code, 409)
        self.assertEqual(Refund.objects.count(), 1)
        client_factory.return_value.payment.refund.assert_not_called()

    @patch('payments.services._client')
    def test_refund_api_duplicate_idempotency_key_does_not_call_provider_twice(self, client_factory):
        staff = User.objects.create_user(
            username='refund-admin-duplicate',
            email='refund-admin-duplicate@example.com',
            password='test-password-123',
            is_staff=True,
        )
        order = self.make_order(amount='100.00', status=Order.Status.PAID)
        Payment.objects.create(
            order=order,
            razorpay_payment_id='pay_refund_duplicate',
            amount=order.total_amount,
            status=Payment.Status.CAPTURED,
        )
        client_factory.return_value.payment.refund.return_value = {
            'id': 'rfnd_api_duplicate',
            'status': 'processed',
        }
        client = APIClient()
        client.force_authenticate(user=staff)

        first = client.post(
            f'/api/payments/orders/{order.pk}/refunds/',
            {'amount': '25.00', 'reason': 'Duplicate protection test'},
            format='json',
            HTTP_IDEMPOTENCY_KEY='refund-api-duplicate-key',
        )
        duplicate = client.post(
            f'/api/payments/orders/{order.pk}/refunds/',
            {'amount': '25.00', 'reason': 'Duplicate protection test'},
            format='json',
            HTTP_IDEMPOTENCY_KEY='refund-api-duplicate-key',
        )

        order.refresh_from_db()
        self.assertEqual(first.status_code, 200)
        self.assertEqual(duplicate.status_code, 200)
        self.assertEqual(Refund.objects.count(), 1)
        self.assertEqual(order.status, Order.Status.PARTIALLY_REFUNDED)
        client_factory.return_value.payment.refund.assert_called_once()

    @patch('payments.services._client')
    def test_refund_webhook_arriving_before_provider_response_is_reconciled(self, client_factory):
        order = self.make_order(amount='100.00', status=Order.Status.PAID)
        payment = Payment.objects.create(
            order=order,
            razorpay_payment_id='pay_early_refund_event',
            amount=order.total_amount,
            status=Payment.Status.CAPTURED,
        )

        def emit_refund_webhook_before_response(*args, **kwargs):
            process_webhook_event('evt_refund_early', 'refund.processed', {
                'payload': {
                    'refund': {
                        'entity': {
                            'id': 'rfnd_early_event',
                            'payment_id': payment.razorpay_payment_id,
                            'status': 'processed',
                        },
                    },
                },
            })
            return {'id': 'rfnd_early_event', 'status': 'pending'}

        client_factory.return_value.payment.refund.side_effect = emit_refund_webhook_before_response

        refund = create_refund(
            order,
            payment,
            Decimal('100.00'),
            'refund-webhook-race-key',
            self.buyer.user,
        )

        order.refresh_from_db()
        self.assertEqual(refund.status, Refund.Status.PROCESSED)
        self.assertEqual(order.status, Order.Status.REFUNDED)
        self.assertIsNotNone(WebhookEvent.objects.get(event_id='evt_refund_early').processed_at)

    def test_checkout_endpoint_rejects_artisan_role(self):
        client = APIClient()
        client.force_authenticate(user=self.artisan_one.user)

        response = client.post(
            '/api/payments/orders/',
            HTTP_IDEMPOTENCY_KEY='artisan-attempt',
        )

        self.assertEqual(response.status_code, 403)

    def test_checkout_endpoint_requires_csrf_token(self):
        client = APIClient(enforce_csrf_checks=True)
        client.force_authenticate(user=self.buyer.user)

        response = client.post(
            '/api/payments/orders/',
            HTTP_IDEMPOTENCY_KEY='csrf-attempt',
        )

        self.assertEqual(response.status_code, 403)

    def test_checkout_endpoint_rejects_invalid_csrf_token(self):
        client = APIClient(enforce_csrf_checks=True)
        client.get('/api/users/csrf/')
        client.force_authenticate(user=self.buyer.user)

        response = client.post(
            '/api/payments/orders/',
            HTTP_IDEMPOTENCY_KEY='invalid-csrf-attempt',
            HTTP_X_CSRFTOKEN='invalid-token',
        )

        self.assertEqual(response.status_code, 403)

    @patch('payments.services._client')
    def test_authenticated_checkout_accepts_bootstrapped_csrf_token(self, client_factory):
        product = self.add_product_to_cart(
            self.buyer, 'Wood bowl', '20.00', 1, artisan=self.artisan_one
        )
        client_factory.return_value.order.create.return_value = {'id': 'order_csrf_valid'}
        client = APIClient(enforce_csrf_checks=True)
        csrf_response = client.get('/api/users/csrf/')
        csrf_token = csrf_response.cookies['csrftoken'].value
        client.force_authenticate(user=self.buyer.user)

        response = client.post(
            '/api/payments/orders/',
            HTTP_IDEMPOTENCY_KEY='valid-csrf-attempt',
            HTTP_X_CSRFTOKEN=csrf_token,
        )

        self.assertEqual(response.status_code, 201)
        self.assertTrue(Order.objects.filter(buyer=self.buyer).exists())
        self.assertEqual(Product.objects.get(pk=product.pk).stock, 9)
