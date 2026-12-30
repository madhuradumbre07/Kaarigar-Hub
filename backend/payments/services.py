import hashlib
import hmac
import logging
from collections import defaultdict
from datetime import timedelta
from decimal import Decimal, DecimalException, ROUND_HALF_UP

import razorpay
import requests
from django.conf import settings
from django.db import IntegrityError, transaction
from django.db.models import F, Sum
from django.utils import timezone

from products.models import Product
from users.models import CartItem, UserProfile

from .models import (
    ArtisanRouteAccount,
    FulfilmentStatusHistory,
    Order,
    OrderItem,
    Payment,
    Refund,
    SimulatedPayout,
    Transfer,
    WebhookEvent,
)

logger = logging.getLogger(__name__)
CENT = Decimal('0.01')


class PaymentServiceError(Exception):
    status_code = 400


class PaymentConfigurationError(PaymentServiceError):
    status_code = 503


class PaymentConflictError(PaymentServiceError):
    status_code = 409


class PaymentProviderError(PaymentServiceError):
    status_code = 502


class PaymentProviderRejectedError(PaymentProviderError):
    status_code = 400


class InvalidPaymentSignature(PaymentServiceError):
    status_code = 400


ORDER_STATUS_TRANSITIONS = {
    Order.Status.PENDING_PAYMENT: {
        Order.Status.PAID,
        Order.Status.PAYMENT_REVIEW,
        Order.Status.EXPIRED,
        Order.Status.CANCELLED,
    },
    Order.Status.PAID: {
        Order.Status.PAYMENT_REVIEW,
        Order.Status.REFUND_PENDING,
        Order.Status.PARTIALLY_REFUNDED,
        Order.Status.REFUNDED,
        Order.Status.CANCELLED,
    },
    Order.Status.PAYMENT_REVIEW: {
        Order.Status.PAID,
        Order.Status.REFUND_PENDING,
        Order.Status.PARTIALLY_REFUNDED,
        Order.Status.REFUNDED,
        Order.Status.CANCELLED,
        Order.Status.EXPIRED,
    },
    Order.Status.EXPIRED: {
        Order.Status.PAYMENT_REVIEW,
        Order.Status.PAID,
    },
    Order.Status.REFUND_PENDING: {
        Order.Status.PAID,
        Order.Status.PARTIALLY_REFUNDED,
        Order.Status.REFUNDED,
    },
    Order.Status.PARTIALLY_REFUNDED: {
        Order.Status.PARTIALLY_REFUNDED,
        Order.Status.REFUND_PENDING,
        Order.Status.REFUNDED,
    },
    Order.Status.REFUNDED: set(),
    Order.Status.CANCELLED: {
        Order.Status.PAYMENT_REVIEW,
    },
}


def validate_order_status_transition(order, new_status):
    if new_status == order.status:
        return
    if new_status not in ORDER_STATUS_TRANSITIONS.get(order.status, set()):
        raise PaymentConflictError(
            f'A payment order cannot transition from {order.status} to {new_status}.'
        )


def transition_order_status(order, new_status, update_fields=None):
    validate_order_status_transition(order, new_status)
    if new_status == order.status:
        return order
    order.status = new_status
    fields = {'status', 'updated_at'}
    if update_fields:
        fields.update(update_fields)
    order.save(update_fields=sorted(fields))
    return order


def _normalise_provider_amount(amount):
    if isinstance(amount, bool) or amount is None:
        raise PaymentServiceError('The payment provider returned an invalid amount.')
    try:
        value = Decimal(str(amount))
    except (TypeError, ValueError, DecimalException):
        raise PaymentServiceError('The payment provider returned an invalid amount.')
    if not value.is_finite() or value < Decimal('0'):
        raise PaymentServiceError('The payment provider returned an invalid amount.')
    return value


def _normalise_provider_currency(currency):
    if not isinstance(currency, str):
        raise PaymentServiceError('The payment provider returned an invalid currency.')
    value = currency.strip().upper()
    if len(value) != 3 or not value.isalpha():
        raise PaymentServiceError('The payment provider returned an invalid currency.')
    return value


FULFILMENT_TRANSITIONS = {
    OrderItem.FulfilmentStatus.PENDING: OrderItem.FulfilmentStatus.PROCESSING,
    OrderItem.FulfilmentStatus.PROCESSING: OrderItem.FulfilmentStatus.PACKED,
    OrderItem.FulfilmentStatus.PACKED: OrderItem.FulfilmentStatus.SHIPPED,
    OrderItem.FulfilmentStatus.SHIPPED: OrderItem.FulfilmentStatus.DELIVERED,
}


def update_order_item_fulfilment_status(item, new_status, changed_by):
    if item.order.status != Order.Status.PAID:
        raise PaymentConflictError(
            'Fulfilment can only be updated for paid orders.'
        )

    if item.fulfilment_status == new_status:
        return item

    if FULFILMENT_TRANSITIONS.get(item.fulfilment_status) != new_status:
        raise PaymentConflictError(
            f'Invalid fulfilment transition from {item.fulfilment_status} to {new_status}.'
        )

    with transaction.atomic():
        locked_item = OrderItem.objects.select_for_update().select_related('order').get(pk=item.pk)
        if locked_item.order.status != Order.Status.PAID:
            raise PaymentConflictError(
                'Fulfilment can only be updated for paid orders.'
            )
        if FULFILMENT_TRANSITIONS.get(locked_item.fulfilment_status) != new_status:
            raise PaymentConflictError(
                f'Invalid fulfilment transition from {locked_item.fulfilment_status} to {new_status}.'
            )
        locked_item.fulfilment_status = new_status
        locked_item.fulfilment_updated_at = timezone.now()
        locked_item.save(update_fields=['fulfilment_status', 'fulfilment_updated_at'])
        FulfilmentStatusHistory.objects.create(
            item=locked_item,
            status=new_status,
            changed_by=changed_by,
        )
    item.fulfilment_status = locked_item.fulfilment_status
    item.fulfilment_updated_at = locked_item.fulfilment_updated_at
    return item


def _client():
    key_id = settings.RAZORPAY_KEY_ID
    key_secret = settings.RAZORPAY_KEY_SECRET
    if not key_id or not key_secret:
        raise PaymentConfigurationError('Razorpay credentials are not configured on the server.')
    if settings.RAZORPAY_TEST_MODE and not key_id.startswith('rzp_test_'):
        raise PaymentConfigurationError('Test Mode requires a Razorpay test key.')
    if not settings.RAZORPAY_TEST_MODE and not key_id.startswith('rzp_live_'):
        raise PaymentConfigurationError('Live Mode requires a Razorpay live key.')
    return razorpay.Client(auth=(key_id, key_secret))


def to_paise(amount):
    return int((Decimal(amount) * 100).quantize(Decimal('1'), rounding=ROUND_HALF_UP))


def _provider_call(call, *args, **kwargs):
    try:
        return call(*args, **kwargs)
    except razorpay.errors.BadRequestError as exc:
        provider_message = ' '.join(str(exc).split())[:300]
        if not provider_message:
            provider_message = 'The provider rejected the request.'
        logger.warning('Razorpay rejected a request: %s', provider_message)
        raise PaymentProviderRejectedError(
            f'Razorpay rejected the order request: {provider_message}'
        ) from exc
    except (
        razorpay.errors.GatewayError,
        razorpay.errors.ServerError,
        requests.exceptions.RequestException,
    ) as exc:
        logger.warning('Razorpay request failed (%s).', type(exc).__name__)
        raise PaymentProviderError('Razorpay could not complete the request.') from exc


def _create_or_find_provider_order(client, data, receipt):
    try:
        return _provider_call(client.order.create, data)
    except PaymentProviderError as create_error:
        try:
            response = _provider_call(client.order.all, {'receipt': receipt})
        except PaymentProviderError:
            raise create_error
        existing_orders = response.get('items', []) if isinstance(response, dict) else []
        matching = [item for item in existing_orders if item.get('receipt') == receipt and item.get('id')]
        if len(matching) == 1:
            return matching[0]
        raise create_error


def release_order_stock(order):
    if not order.stock_reserved:
        return
    for item in order.items.select_related('product'):
        if item.product_id:
            Product.objects.filter(pk=item.product_id).update(stock=F('stock') + item.quantity)
    order.stock_reserved = False


def cancel_pending_order(order, buyer):
    if order.buyer_id != buyer.pk:
        raise Order.DoesNotExist('Order was not found.')
    if order.status == Order.Status.CANCELLED:
        return order
    if order.status != Order.Status.PENDING_PAYMENT:
        raise PaymentConflictError(
            'Only pending, unpaid orders can be cancelled.'
        )
    if order.is_expired:
        transition_order_status(order, Order.Status.EXPIRED)
        release_order_stock(order)
        order.save(update_fields=['stock_reserved', 'updated_at'])
        raise PaymentConflictError(
            'This checkout has expired and can no longer be cancelled.'
        )
    with transaction.atomic():
        order = Order.objects.select_for_update().get(pk=order.pk)
        if order.status == Order.Status.CANCELLED:
            return order
        if order.status != Order.Status.PENDING_PAYMENT:
            raise PaymentConflictError(
                'Only pending, unpaid orders can be cancelled.'
            )
        if order.is_expired:
            transition_order_status(order, Order.Status.EXPIRED)
            release_order_stock(order)
            order.save(update_fields=['stock_reserved', 'updated_at'])
            raise PaymentConflictError(
                'This checkout has expired and can no longer be cancelled.'
            )
        release_order_stock(order)
        transition_order_status(order, Order.Status.CANCELLED)
        order.save(update_fields=['stock_reserved', 'updated_at'])
    return order


def _cart_matches_order(cart_items, order):
    current = {
        row.product_id: (row.quantity, row.product.price)
        for row in cart_items
    }
    saved = {
        item.product_id: (item.quantity, item.unit_price)
        for item in order.items.all()
    }
    return current == saved


def _seller_name(profile):
    return profile.store_name or profile.user.get_full_name() or 'Artisan'


def _active_route_accounts(artisan_ids):
    accounts = {
        account.artisan_id: account
        for account in ArtisanRouteAccount.objects.filter(
            artisan_id__in=artisan_ids,
            is_enabled=True,
        )
    }
    return accounts if len(accounts) == len(set(artisan_ids)) and all(
        account.account_id for account in accounts.values()
    ) else {}


def create_checkout_order(buyer, idempotency_key):
    if not idempotency_key or len(idempotency_key) > 128:
        raise PaymentServiceError('A valid Idempotency-Key header is required.')

    client = _client()
    try:
        with transaction.atomic():
            cart_items = list(
                CartItem.objects.select_for_update()
                .select_related('product__artisan__user')
                .filter(buyer=buyer)
                .order_by('id')
            )
            existing = Order.objects.select_for_update().filter(
                buyer=buyer,
                idempotency_key=idempotency_key,
            ).first()
            if existing:
                if (
                    existing.status == Order.Status.PENDING_PAYMENT
                    and not _cart_matches_order(cart_items, existing)
                ):
                    raise PaymentConflictError(
                        'This checkout key was already used for a different cart.'
                    )
                if existing.is_expired:
                    release_order_stock(existing)
                    transition_order_status(
                        existing,
                        Order.Status.EXPIRED,
                        {'stock_reserved'},
                    )
                return existing
            if not cart_items:
                raise PaymentServiceError('The cart is empty.')

            if Order.objects.filter(
                buyer=buyer,
                status=Order.Status.PAYMENT_REVIEW,
            ).exists():
                raise PaymentConflictError(
                    'A previous captured payment needs review before another checkout can start.'
                )

            pending_orders = list(
                Order.objects.select_for_update()
                .filter(buyer=buyer, status=Order.Status.PENDING_PAYMENT)
                .order_by('-created_at')
            )
            for pending in pending_orders:
                if pending.is_expired:
                    release_order_stock(pending)
                    transition_order_status(
                        pending,
                        Order.Status.EXPIRED,
                        {'stock_reserved'},
                    )
                elif _cart_matches_order(cart_items, pending):
                    return pending
                else:
                    raise PaymentConflictError(
                        'A different checkout is still pending. Complete it or retry after it expires.'
                    )

            line_data = []
            seller_totals = defaultdict(lambda: {
                'gross': Decimal('0.00'),
                'commission': Decimal('0.00'),
                'earnings': Decimal('0.00'),
                'artisan': None,
            })
            subtotal = Decimal('0.00')
            commission_total = Decimal('0.00')
            for cart_item in cart_items:
                product = cart_item.product
                artisan = product.artisan
                if cart_item.quantity < 1 or product.price <= 0 or product.stock < cart_item.quantity:
                    raise PaymentConflictError(f'{product.name} is no longer available in that quantity.')
                if not artisan or artisan.role != UserProfile.Role.ARTISAN:
                    raise PaymentServiceError(
                        f'{product.name} has no valid artisan owner and cannot be checked out.'
                    )
                gross = (product.price * cart_item.quantity).quantize(CENT)
                commission = (gross * settings.MARKETPLACE_COMMISSION_PERCENT / Decimal('100')).quantize(
                    CENT,
                    rounding=ROUND_HALF_UP,
                )
                earnings = gross - commission
                subtotal += gross
                commission_total += commission
                seller = seller_totals[artisan.pk]
                seller['artisan'] = artisan
                seller['gross'] += gross
                seller['commission'] += commission
                seller['earnings'] += earnings
                line_data.append({
                    'cart_item': cart_item,
                    'product': product,
                    'artisan': artisan,
                    'gross': gross,
                    'commission': commission,
                    'earnings': earnings,
                })

            subtotal = subtotal.quantize(CENT)
            commission_total = commission_total.quantize(CENT)
            earnings_total = (subtotal - commission_total).quantize(CENT)
            expires_at = timezone.now() + timedelta(minutes=15)
            receipt_hash = hashlib.sha256(
                f'{buyer.pk}:{idempotency_key}'.encode('utf-8')
            ).hexdigest()[:32]
            receipt = f'kh-{receipt_hash}'
            order = Order.objects.create(
                buyer=buyer,
                subtotal=subtotal,
                commission_amount=commission_total,
                artisan_earnings=earnings_total,
                total_amount=subtotal,
                commission_rate=settings.MARKETPLACE_COMMISSION_PERCENT,
                idempotency_key=idempotency_key,
                receipt=receipt,
                expires_at=expires_at,
            )

            for line in line_data:
                product = line['product']
                if not Product.objects.filter(
                    pk=product.pk,
                    stock__gte=line['cart_item'].quantity,
                ).update(stock=F('stock') - line['cart_item'].quantity):
                    raise PaymentConflictError(f'{product.name} is no longer available in that quantity.')
                OrderItem.objects.create(
                    order=order,
                    product=product,
                    artisan=line['artisan'],
                    product_name=product.name,
                    artisan_name=_seller_name(line['artisan']),
                    quantity=line['cart_item'].quantity,
                    unit_price=product.price,
                    gross_amount=line['gross'],
                    commission_amount=line['commission'],
                    artisan_earnings=line['earnings'],
                )

            artisan_ids = [data['artisan'].pk for data in seller_totals.values()]
            route_accounts = _active_route_accounts(artisan_ids) if settings.RAZORPAY_ROUTE_ENABLED else {}
            can_route = settings.RAZORPAY_ROUTE_ENABLED and len(route_accounts) == len(set(artisan_ids))
            provider_transfers = []
            for artisan_id, seller in seller_totals.items():
                linked_account_id = route_accounts[artisan_id].account_id if can_route else ''
                if not settings.RAZORPAY_ROUTE_ENABLED:
                    transfer_status = Transfer.Status.ROUTE_DISABLED
                elif not can_route:
                    transfer_status = Transfer.Status.ACCOUNT_NOT_CONFIGURED
                else:
                    transfer_status = Transfer.Status.PENDING
                    provider_transfers.append({
                        'account': linked_account_id,
                        'amount': to_paise(seller['earnings']),
                        'currency': 'INR',
                        'notes': {'marketplace_receipt': receipt},
                    })
                Transfer.objects.create(
                    order=order,
                    artisan=seller['artisan'],
                    gross_amount=seller['gross'],
                    commission_amount=seller['commission'],
                    amount=seller['earnings'],
                    linked_account_id=linked_account_id,
                    status=transfer_status,
                )

            provider_order_data = {
                'amount': to_paise(order.total_amount),
                'currency': order.currency,
                'receipt': order.receipt,
            }
            if provider_transfers:
                provider_order_data['transfers'] = provider_transfers
            provider_order = _create_or_find_provider_order(client, provider_order_data, receipt)
            provider_order_id = provider_order.get('id')
            if not provider_order_id:
                raise PaymentProviderError('Razorpay returned an invalid order response.')
            order.razorpay_order_id = provider_order_id
            order.save(update_fields=['razorpay_order_id', 'updated_at'])
            order.stock_reserved = True
            order.save(update_fields=['stock_reserved', 'updated_at'])
            return order
    except IntegrityError:
        existing = Order.objects.filter(buyer=buyer, idempotency_key=idempotency_key).first()
        if existing and not existing.is_expired:
            return existing
        raise


def checkout_order_payload(order):
    return {
        'id': order.pk,
        'razorpay_order_id': order.razorpay_order_id,
        'key_id': settings.RAZORPAY_KEY_ID,
        'amount': to_paise(order.total_amount),
        'currency': order.currency,
        'status': order.status,
        'subtotal': str(order.subtotal),
        'expires_at': order.expires_at.isoformat(),
    }


def _apply_settlement_event(event):
    transfers = Transfer.objects.filter(settlement_id=event.resource_id)
    if not transfers.exists():
        return False
    for transfer in transfers:
        if transfer.status != Transfer.Status.REVERSED:
            transfer.status = Transfer.Status.SETTLED
            transfer.save(update_fields=['status', 'updated_at'])
    event.processed_at = timezone.now()
    event.save(update_fields=['processed_at'])
    return True


def _apply_transfer_event(event, order):
    if not event.recipient_account_id:
        return False
    transfer = Transfer.objects.filter(
        order=order,
        linked_account_id=event.recipient_account_id,
    ).first()
    if not transfer:
        return False
    status_map = {
        'created': Transfer.Status.CREATED,
        'processed': Transfer.Status.PROCESSED,
        'settled': Transfer.Status.SETTLED,
        'failed': Transfer.Status.FAILED,
        'reversed': Transfer.Status.REVERSED,
    }
    status = status_map.get(event.resource_status.lower())
    status_rank = {
        Transfer.Status.ROUTE_DISABLED: 0,
        Transfer.Status.ACCOUNT_NOT_CONFIGURED: 0,
        Transfer.Status.PENDING: 1,
        Transfer.Status.CREATED: 2,
        Transfer.Status.FAILED: 3,
        Transfer.Status.PROCESSED: 4,
        Transfer.Status.SETTLED: 5,
        Transfer.Status.REVERSED: 6,
    }
    if status and status_rank[status] >= status_rank[transfer.status]:
        transfer.status = status
    if event.resource_id:
        transfer.razorpay_transfer_id = event.resource_id
    if event.settlement_id:
        transfer.settlement_id = event.settlement_id
    transfer.save(update_fields=['status', 'razorpay_transfer_id', 'settlement_id', 'updated_at'])
    event.processed_at = timezone.now()
    event.save(update_fields=['processed_at'])
    if transfer.settlement_id:
        for settlement_event in WebhookEvent.objects.filter(
            event_type='settlement.processed',
            resource_id=transfer.settlement_id,
            processed_at__isnull=True,
        ):
            _apply_settlement_event(settlement_event)
    return True


def _has_verified_order_payment(order):
    return (
        order.status == Order.Status.PAID
        and not order.items.filter(artisan__isnull=True).exists()
        and order.payments.filter(
            status=Payment.Status.CAPTURED,
            amount=order.total_amount,
            currency=order.currency,
        ).exists()
    )


def create_simulated_payouts_for_order(order):
    with transaction.atomic():
        order = Order.objects.select_for_update().get(pk=order.pk)
        if not _has_verified_order_payment(order):
            raise PaymentConflictError(
                'A matching captured payment is required before creating simulated payouts.'
            )

        snapshots = (
            OrderItem.objects
            .filter(order=order, artisan__isnull=False)
            .values('artisan_id')
            .order_by('artisan_id')
            .annotate(
                gross_amount=Sum('gross_amount'),
                commission_amount=Sum('commission_amount'),
                earnings=Sum('artisan_earnings'),
            )
        )
        payouts = []
        for snapshot in snapshots:
            payout, _ = SimulatedPayout.objects.get_or_create(
                order=order,
                artisan_id=snapshot['artisan_id'],
                defaults={
                    'gross_amount': snapshot['gross_amount'],
                    'commission_amount': snapshot['commission_amount'],
                    'amount': snapshot['earnings'],
                    'currency': order.currency,
                },
            )
            payouts.append(payout)
        return payouts


def update_simulated_payout_status(payout_id, new_status, updated_by):
    transitions = {
        SimulatedPayout.Status.PENDING: {
            SimulatedPayout.Status.ELIGIBLE,
            SimulatedPayout.Status.FAILED,
        },
        SimulatedPayout.Status.ELIGIBLE: {
            SimulatedPayout.Status.PROCESSING,
            SimulatedPayout.Status.FAILED,
        },
        SimulatedPayout.Status.PROCESSING: {
            SimulatedPayout.Status.SIMULATED_PAID,
            SimulatedPayout.Status.FAILED,
        },
        SimulatedPayout.Status.FAILED: {
            SimulatedPayout.Status.ELIGIBLE,
        },
        SimulatedPayout.Status.SIMULATED_PAID: set(),
    }
    if new_status not in SimulatedPayout.Status.values:
        raise PaymentServiceError('Invalid simulated payout status.')

    with transaction.atomic():
        payout = SimulatedPayout.objects.select_for_update().select_related(
            'order'
        ).get(pk=payout_id)
        if new_status == payout.status:
            return payout
        if new_status not in transitions[payout.status]:
            raise PaymentConflictError(
                f'A payout cannot transition from {payout.status} to {new_status}.'
            )
        if new_status in {
            SimulatedPayout.Status.ELIGIBLE,
            SimulatedPayout.Status.PROCESSING,
            SimulatedPayout.Status.SIMULATED_PAID,
        } and not _has_verified_order_payment(payout.order):
            raise PaymentConflictError(
                'A matching captured payment is required before this payout can proceed.'
            )

        payout.status = new_status
        payout.updated_by = updated_by
        update_fields = ['status', 'updated_by', 'updated_at']
        if new_status == SimulatedPayout.Status.SIMULATED_PAID:
            payout.simulated_paid_at = timezone.now()
            update_fields.append('simulated_paid_at')
        payout.save(update_fields=update_fields)
        return payout


def _mark_paid(order):
    if order.status in (Order.Status.EXPIRED, Order.Status.CANCELLED):
        transition_order_status(order, Order.Status.PAYMENT_REVIEW)
    elif order.status not in (
        Order.Status.PAYMENT_REVIEW,
        Order.Status.REFUND_PENDING,
        Order.Status.PARTIALLY_REFUNDED,
        Order.Status.REFUNDED,
    ):
        transition_order_status(order, Order.Status.PAID)
    if order.status == Order.Status.PAID:
        if order.items.filter(artisan__isnull=True).exists():
            transition_order_status(order, Order.Status.PAYMENT_REVIEW)
            return
        order.stock_reserved = False
        order.save(update_fields=['status', 'stock_reserved', 'updated_at'])
        create_simulated_payouts_for_order(order)
        for item in order.items.all():
            if item.product_id:
                CartItem.objects.filter(
                    buyer=order.buyer,
                    product_id=item.product_id,
                    quantity=item.quantity,
                ).delete()
    else:
        order.save(update_fields=['status', 'updated_at'])


def _upsert_provider_payment(order, payment_id, amount, currency, status, method=''):
    if not payment_id:
        raise PaymentServiceError('Payment provider response did not include a payment ID.')
    provider_amount = _normalise_provider_amount(amount)
    provider_currency = _normalise_provider_currency(currency)
    amount = provider_amount / Decimal('100')
    payment, created = Payment.objects.get_or_create(
        razorpay_payment_id=payment_id,
        defaults={
            'order': order,
            'amount': amount,
            'currency': currency,
            'status': Payment.Status.CREATED,
            'method': method or '',
        },
    )
    if not created and payment.order_id != order.pk:
        raise PaymentConflictError('This payment is already associated with another order.')
    payment.amount = amount
    payment.currency = provider_currency
    if method:
        payment.method = method
    if status == 'captured':
        payment.status = Payment.Status.CAPTURED
        if to_paise(payment.amount) != to_paise(order.total_amount) or payment.currency != order.currency:
            transition_order_status(order, Order.Status.PAYMENT_REVIEW)
            payment.save()
        else:
            payment.save()
            _mark_paid(order)
            return payment
    elif status == 'authorized' and payment.status == Payment.Status.CREATED:
        payment.status = Payment.Status.AUTHORIZED
    elif status == 'failed' and payment.status != Payment.Status.CAPTURED:
        payment.status = Payment.Status.FAILED
    payment.save()
    return payment


def verify_checkout_payment(buyer, order_id, razorpay_order_id, payment_id, signature):
    if not payment_id or not signature:
        raise InvalidPaymentSignature('Payment ID and signature are required.')
    client = _client()
    with transaction.atomic():
        order = Order.objects.select_for_update().filter(
            pk=order_id,
            buyer=buyer,
        ).first()
        if not order or not order.razorpay_order_id:
            raise PaymentConflictError('Checkout order was not found.')
        if razorpay_order_id != order.razorpay_order_id:
            raise PaymentConflictError('The payment does not belong to this checkout order.')
        try:
            client.utility.verify_payment_signature({
                'razorpay_order_id': order.razorpay_order_id,
                'razorpay_payment_id': payment_id,
                'razorpay_signature': signature,
            })
        except razorpay.errors.SignatureVerificationError as exc:
            raise InvalidPaymentSignature('Razorpay payment signature is invalid.') from exc

        provider_payment = _provider_call(client.payment.fetch, payment_id)
        if provider_payment.get('order_id') != order.razorpay_order_id:
            raise PaymentConflictError('The payment does not belong to this checkout order.')
        payment = _upsert_provider_payment(
            order,
            payment_id,
            provider_payment.get('amount', 0),
            provider_payment.get('currency', order.currency),
            provider_payment.get('status', ''),
            provider_payment.get('method', ''),
        )
        return order, payment


def _update_order_refund_state(order):
    refunded_amount = order.refunds.filter(status=Refund.Status.PROCESSED).aggregate(
        total=Sum('amount')
    )['total'] or Decimal('0.00')
    pending = order.refunds.filter(status=Refund.Status.PENDING).exists()
    if refunded_amount >= order.total_amount:
        target_status = Order.Status.REFUNDED
    elif refunded_amount > 0:
        target_status = Order.Status.PARTIALLY_REFUNDED
    elif pending:
        target_status = Order.Status.REFUND_PENDING
    else:
        target_status = Order.Status.PAID
    transition_order_status(order, target_status)


def _apply_refund_event(event, refund):
    status_map = {
        'refund.failed': Refund.Status.FAILED,
        'refund.processed': Refund.Status.PROCESSED,
    }
    next_status = status_map.get(event.event_type)
    status_rank = {
        Refund.Status.PENDING: 0,
        Refund.Status.FAILED: 1,
        Refund.Status.PROCESSED: 2,
    }
    if next_status and status_rank[next_status] >= status_rank[refund.status]:
        refund.status = next_status
    if event.resource_id and not refund.razorpay_refund_id:
        refund.razorpay_refund_id = event.resource_id
    refund.save(update_fields=['status', 'razorpay_refund_id', 'updated_at'])
    event.processed_at = timezone.now()
    event.save(update_fields=['processed_at'])
    _update_order_refund_state(refund.order)


def create_refund(order, payment, amount, idempotency_key, actor, reason=''):
    amount = Decimal(amount).quantize(CENT)
    reason = reason[:255]
    if not idempotency_key or len(idempotency_key) > 128:
        raise PaymentServiceError('A valid Idempotency-Key header is required.')
    if amount <= 0:
        raise PaymentServiceError('Refund amount must be greater than zero.')

    with transaction.atomic():
        order = Order.objects.select_for_update().get(pk=order.pk)
        existing = Refund.objects.select_for_update().filter(
            order=order,
            idempotency_key=idempotency_key,
        ).first()
        if existing:
            if existing.amount != amount or existing.reason != reason:
                raise PaymentConflictError(
                    'This refund key was already used with a different refund payload.'
                )
            if existing.status != Refund.Status.PENDING:
                return existing

            client = _client()
            if existing.razorpay_refund_id:
                try:
                    provider_refund = _provider_call(
                        client.refund.fetch,
                        existing.razorpay_refund_id,
                    )
                except PaymentProviderError:
                    logger.warning(
                        'Refund %s reconciliation was uncertain; provider outcome was not changed.',
                        existing.pk,
                    )
                    return existing
                existing.razorpay_refund_id = provider_refund.get('id') or existing.razorpay_refund_id
                provider_status = provider_refund.get('status')
                if provider_status == 'processed':
                    existing.status = Refund.Status.PROCESSED
                elif provider_status == 'failed':
                    existing.status = Refund.Status.FAILED
                existing.save(update_fields=['razorpay_refund_id', 'status', 'updated_at'])
                _update_order_refund_state(order)
                return existing

            refund = existing
            reverse_all = existing.reverse_all
        else:
            if payment.order_id != order.pk or payment.status != Payment.Status.CAPTURED:
                raise PaymentConflictError('A captured payment is required before a refund.')
            reserved_refunds = order.refunds.exclude(status=Refund.Status.FAILED).aggregate(
                total=Sum('amount')
            )['total'] or Decimal('0.00')
            remaining = order.total_amount - reserved_refunds
            if amount > remaining:
                raise PaymentConflictError('Refund amount exceeds the remaining refundable balance.')

            route_transfers = order.transfers.exclude(
                status__in=[Transfer.Status.ROUTE_DISABLED, Transfer.Status.ACCOUNT_NOT_CONFIGURED]
            ).exists()
            prior_refunds = order.refunds.exclude(status=Refund.Status.FAILED).exists()
            reverse_all = False
            if route_transfers:
                if prior_refunds or amount != order.total_amount:
                    raise PaymentConflictError(
                        'Route-backed orders can only be fully refunded once; partial transfer reversals require manual review.'
                    )
                reverse_all = True
            client = _client()
            refund = Refund.objects.create(
                order=order,
                payment=payment,
                initiated_by=actor,
                amount=amount,
                idempotency_key=idempotency_key,
                reverse_all=reverse_all,
                reason=reason,
            )
            transition_order_status(order, Order.Status.REFUND_PENDING)

    refund_data = {'amount': to_paise(amount)}
    if reverse_all:
        refund_data['reverse_all'] = True
    if reason:
        refund_data['notes'] = {'reason': reason}
    try:
        provider_refund = _provider_call(
            client.payment.refund,
            payment.razorpay_payment_id,
            refund_data,
            headers={'X-Razorpay-Idempotency': idempotency_key},
        )
    except PaymentProviderRejectedError:
        refund.status = Refund.Status.FAILED
        refund.save(update_fields=['status', 'updated_at'])
        _update_order_refund_state(order)
        raise
    except PaymentProviderError:
        logger.error('Refund %s remains pending after provider request failure.', refund.pk)
        raise
    refund.razorpay_refund_id = provider_refund.get('id')
    provider_status = provider_refund.get('status')
    if provider_status == 'processed':
        refund.status = Refund.Status.PROCESSED
    elif provider_status == 'failed':
        refund.status = Refund.Status.FAILED
    else:
        refund.status = Refund.Status.PENDING
    refund.save(update_fields=['razorpay_refund_id', 'status', 'updated_at'])
    if refund.razorpay_refund_id:
        for event in WebhookEvent.objects.filter(
            event_type__startswith='refund.',
            resource_id=refund.razorpay_refund_id,
            processed_at__isnull=True,
        ):
            _apply_refund_event(event, refund)
    _update_order_refund_state(order)
    return refund


def _webhook_entity(payload, category):
    if not isinstance(payload, dict):
        raise PaymentServiceError('The webhook payload must be a JSON object.')
    payload_section = payload.get('payload')
    if not isinstance(payload_section, dict):
        raise PaymentServiceError('The webhook payload is missing its payload section.')
    category_section = payload_section.get(category)
    if not isinstance(category_section, dict):
        raise PaymentServiceError(f'The {category} webhook payload is malformed.')
    entity = category_section.get('entity')
    if not isinstance(entity, dict):
        raise PaymentServiceError(f'The {category} webhook entity is malformed.')
    return entity


def process_webhook_event(event_id, event_type, payload):
    resource = {}
    if event_type.startswith('transfer.'):
        resource = _webhook_entity(payload, 'transfer')
        if not str(resource.get('id') or '').strip():
            raise PaymentServiceError('The transfer webhook payload is missing a transfer ID.')
    elif event_type.startswith('refund.'):
        resource = _webhook_entity(payload, 'refund')
        if not str(resource.get('id') or '').strip():
            raise PaymentServiceError('The refund webhook payload is missing a refund ID.')
    elif event_type.startswith('settlement.'):
        resource = _webhook_entity(payload, 'settlement')
        if not str(resource.get('id') or '').strip():
            raise PaymentServiceError('The settlement webhook payload is missing a settlement ID.')
    event, created = WebhookEvent.objects.get_or_create(
        event_id=event_id,
        defaults={
            'event_type': event_type,
            'resource_id': str(resource.get('id') or ''),
            'source_id': str(resource.get('source') or resource.get('payment_id') or ''),
            'recipient_account_id': str(resource.get('recipient') or ''),
            'resource_status': str(resource.get('status') or ''),
            'settlement_id': str(
                resource.get('recipient_settlement_id') or resource.get('settlement_id') or ''
            ),
        },
    )
    if not created:
        return False

    if event_type.startswith('payment.'):
        payment_resource = _webhook_entity(payload, 'payment')
        payment_id = str(payment_resource.get('id') or '').strip()
        order_id = str(payment_resource.get('order_id') or '').strip()
        if not payment_id:
            raise PaymentServiceError('The payment webhook payload is missing a payment ID.')
        if event_type in ('payment.authorized', 'payment.captured', 'payment.failed') and not order_id:
            raise PaymentServiceError('The payment webhook payload is missing an order ID.')
        if order_id:
            order = Order.objects.filter(razorpay_order_id=order_id).first()
            if order:
                _upsert_provider_payment(
                    order,
                    payment_id,
                    payment_resource.get('amount', 0),
                    payment_resource.get('currency', order.currency),
                    payment_resource.get('status', event_type.split('.', 1)[1]),
                    payment_resource.get('method', ''),
                )
    elif event_type.startswith('refund.'):
        refund = Refund.objects.filter(
            razorpay_refund_id=event.resource_id
        ).select_related('order').first()
        if refund:
            _apply_refund_event(event, refund)
    elif event_type.startswith('transfer.'):
        order = Order.objects.filter(razorpay_order_id=event.source_id).first()
        if order:
            _apply_transfer_event(event, order)
    elif event_type == 'settlement.processed':
        _apply_settlement_event(event)

    if not event.processed_at and not event_type.startswith(('transfer.', 'refund.', 'settlement.')):
        event.processed_at = timezone.now()
        event.save(update_fields=['processed_at'])
    return True


def verify_webhook_signature(raw_body, signature):
    secret = settings.RAZORPAY_WEBHOOK_SECRET
    if not secret:
        raise PaymentConfigurationError('Razorpay webhook secret is not configured on the server.')
    expected = hmac.new(
        secret.encode('utf-8'),
        raw_body,
        hashlib.sha256,
    ).hexdigest()
    if not hmac.compare_digest(expected, signature or ''):
        raise InvalidPaymentSignature('Razorpay webhook signature is invalid.')
