from django.conf import settings
from django.db import models
from django.db.models import Q
from django.utils import timezone


class Order(models.Model):
    class Status(models.TextChoices):
        PENDING_PAYMENT = 'PENDING_PAYMENT', 'Pending payment'
        PAID = 'PAID', 'Paid'
        PAYMENT_REVIEW = 'PAYMENT_REVIEW', 'Payment review'
        EXPIRED = 'EXPIRED', 'Expired'
        REFUND_PENDING = 'REFUND_PENDING', 'Refund pending'
        PARTIALLY_REFUNDED = 'PARTIALLY_REFUNDED', 'Partially refunded'
        REFUNDED = 'REFUNDED', 'Refunded'
        CANCELLED = 'CANCELLED', 'Cancelled'

    buyer = models.ForeignKey(
        'users.UserProfile',
        on_delete=models.PROTECT,
        related_name='orders',
    )
    status = models.CharField(
        max_length=24,
        choices=Status.choices,
        default=Status.PENDING_PAYMENT,
    )
    currency = models.CharField(max_length=3, default='INR')
    subtotal = models.DecimalField(max_digits=14, decimal_places=2)
    commission_amount = models.DecimalField(max_digits=14, decimal_places=2)
    artisan_earnings = models.DecimalField(max_digits=14, decimal_places=2)
    total_amount = models.DecimalField(max_digits=14, decimal_places=2)
    commission_rate = models.DecimalField(max_digits=5, decimal_places=2)
    idempotency_key = models.CharField(max_length=128)
    receipt = models.CharField(max_length=40, unique=True)
    razorpay_order_id = models.CharField(max_length=64, unique=True, null=True, blank=True)
    stock_reserved = models.BooleanField(default=False)
    expires_at = models.DateTimeField()
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-created_at', '-id']
        constraints = [
            models.UniqueConstraint(
                fields=['buyer', 'idempotency_key'],
                name='unique_buyer_payment_idempotency_key',
            ),
        ]

    def __str__(self):
        return f'{self.receipt} ({self.status})'

    @property
    def is_expired(self):
        return self.status == self.Status.PENDING_PAYMENT and self.expires_at <= timezone.now()


class OrderItem(models.Model):
    class FulfilmentStatus(models.TextChoices):
        PENDING = 'PENDING', 'Pending'
        PROCESSING = 'PROCESSING', 'Processing'
        PACKED = 'PACKED', 'Packed'
        SHIPPED = 'SHIPPED', 'Shipped'
        DELIVERED = 'DELIVERED', 'Delivered'

    order = models.ForeignKey(Order, on_delete=models.CASCADE, related_name='items')
    product = models.ForeignKey(
        'products.Product',
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='order_items',
    )
    artisan = models.ForeignKey(
        'users.UserProfile',
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='order_items',
    )
    product_name = models.CharField(max_length=200)
    artisan_name = models.CharField(max_length=200, blank=True)
    quantity = models.PositiveIntegerField()
    unit_price = models.DecimalField(max_digits=10, decimal_places=2)
    gross_amount = models.DecimalField(max_digits=14, decimal_places=2)
    commission_amount = models.DecimalField(max_digits=14, decimal_places=2)
    artisan_earnings = models.DecimalField(max_digits=14, decimal_places=2)
    fulfilment_status = models.CharField(
        max_length=20,
        choices=FulfilmentStatus.choices,
        default=FulfilmentStatus.PENDING,
    )
    fulfilment_updated_at = models.DateTimeField(default=timezone.now)

    class Meta:
        ordering = ['id']


class FulfilmentStatusHistory(models.Model):
    item = models.ForeignKey(
        OrderItem,
        on_delete=models.CASCADE,
        related_name='fulfilment_history',
    )
    status = models.CharField(
        max_length=20,
        choices=OrderItem.FulfilmentStatus.choices,
    )
    changed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='fulfilment_status_changes',
    )
    changed_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['changed_at', 'id']


class Payment(models.Model):
    class Status(models.TextChoices):
        CREATED = 'CREATED', 'Created'
        AUTHORIZED = 'AUTHORIZED', 'Authorized'
        CAPTURED = 'CAPTURED', 'Captured'
        FAILED = 'FAILED', 'Failed'
        REFUNDED = 'REFUNDED', 'Refunded'

    order = models.ForeignKey(Order, on_delete=models.PROTECT, related_name='payments')
    razorpay_payment_id = models.CharField(max_length=64, unique=True)
    amount = models.DecimalField(max_digits=14, decimal_places=2)
    currency = models.CharField(max_length=3, default='INR')
    status = models.CharField(max_length=12, choices=Status.choices, default=Status.CREATED)
    method = models.CharField(max_length=32, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-created_at', '-id']


class ArtisanRouteAccount(models.Model):
    artisan = models.OneToOneField(
        'users.UserProfile',
        on_delete=models.CASCADE,
        related_name='route_account',
        limit_choices_to={'role': 'ARTISAN'},
    )
    account_id = models.CharField(max_length=64, blank=True)
    is_enabled = models.BooleanField(default=False)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=['account_id'],
                condition=~Q(account_id=''),
                name='unique_nonempty_razorpay_route_account',
            ),
        ]

    def __str__(self):
        return f'Route account for artisan profile {self.artisan_id}'


class Transfer(models.Model):
    class Status(models.TextChoices):
        ROUTE_DISABLED = 'ROUTE_DISABLED', 'Route disabled'
        ACCOUNT_NOT_CONFIGURED = 'ACCOUNT_NOT_CONFIGURED', 'Account not configured'
        PENDING = 'PENDING', 'Pending'
        CREATED = 'CREATED', 'Created'
        PROCESSED = 'PROCESSED', 'Processed'
        SETTLED = 'SETTLED', 'Settled'
        FAILED = 'FAILED', 'Failed'
        REVERSED = 'REVERSED', 'Reversed'

    order = models.ForeignKey(Order, on_delete=models.PROTECT, related_name='transfers')
    artisan = models.ForeignKey(
        'users.UserProfile',
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='marketplace_transfers',
    )
    gross_amount = models.DecimalField(max_digits=14, decimal_places=2)
    commission_amount = models.DecimalField(max_digits=14, decimal_places=2)
    amount = models.DecimalField(max_digits=14, decimal_places=2)
    linked_account_id = models.CharField(max_length=64, blank=True)
    razorpay_transfer_id = models.CharField(max_length=64, unique=True, null=True, blank=True)
    settlement_id = models.CharField(max_length=64, blank=True)
    status = models.CharField(
        max_length=24,
        choices=Status.choices,
        default=Status.ACCOUNT_NOT_CONFIGURED,
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=['order', 'artisan'],
                name='unique_order_artisan_transfer',
            ),
        ]


class SimulatedPayout(models.Model):
    class Status(models.TextChoices):
        PENDING = 'PENDING', 'Pending'
        ELIGIBLE = 'ELIGIBLE', 'Eligible'
        PROCESSING = 'PROCESSING', 'Processing'
        SIMULATED_PAID = 'SIMULATED_PAID', 'Simulated paid'
        FAILED = 'FAILED', 'Failed'

    order = models.ForeignKey(
        Order,
        on_delete=models.PROTECT,
        related_name='simulated_payouts',
    )
    artisan = models.ForeignKey(
        'users.UserProfile',
        on_delete=models.PROTECT,
        related_name='simulated_payouts',
    )
    gross_amount = models.DecimalField(max_digits=14, decimal_places=2)
    commission_amount = models.DecimalField(max_digits=14, decimal_places=2)
    amount = models.DecimalField(max_digits=14, decimal_places=2)
    currency = models.CharField(max_length=3, default='INR')
    status = models.CharField(
        max_length=20,
        choices=Status.choices,
        default=Status.PENDING,
    )
    updated_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='updated_simulated_payouts',
    )
    simulated_paid_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-created_at', '-id']
        constraints = [
            models.UniqueConstraint(
                fields=['order', 'artisan'],
                name='unique_order_artisan_simulated_payout',
            ),
        ]


class Refund(models.Model):
    class Status(models.TextChoices):
        PENDING = 'PENDING', 'Pending'
        PROCESSED = 'PROCESSED', 'Processed'
        FAILED = 'FAILED', 'Failed'

    order = models.ForeignKey(Order, on_delete=models.PROTECT, related_name='refunds')
    payment = models.ForeignKey(Payment, on_delete=models.PROTECT, related_name='refunds')
    initiated_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='initiated_marketplace_refunds',
    )
    amount = models.DecimalField(max_digits=14, decimal_places=2)
    idempotency_key = models.CharField(max_length=128)
    razorpay_refund_id = models.CharField(max_length=64, unique=True, null=True, blank=True)
    status = models.CharField(max_length=12, choices=Status.choices, default=Status.PENDING)
    reverse_all = models.BooleanField(default=False)
    reason = models.CharField(max_length=255, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-created_at', '-id']
        constraints = [
            models.UniqueConstraint(
                fields=['order', 'idempotency_key'],
                name='unique_order_refund_idempotency_key',
            ),
        ]


class WebhookEvent(models.Model):
    event_id = models.CharField(max_length=128, unique=True)
    event_type = models.CharField(max_length=80)
    resource_id = models.CharField(max_length=64, blank=True)
    source_id = models.CharField(max_length=64, blank=True)
    recipient_account_id = models.CharField(max_length=64, blank=True)
    resource_status = models.CharField(max_length=24, blank=True)
    settlement_id = models.CharField(max_length=64, blank=True)
    processed_at = models.DateTimeField(null=True, blank=True)
    received_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-received_at', '-id']
