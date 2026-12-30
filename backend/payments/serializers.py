from decimal import Decimal

from django.db.models import Max
from rest_framework import serializers

from .models import (
    FulfilmentStatusHistory,
    Order,
    OrderItem,
    Payment,
    Refund,
    SimulatedPayout,
    Transfer,
)


class PaymentReadSerializer(serializers.ModelSerializer):
    class Meta:
        model = Payment
        fields = ['amount', 'currency', 'status', 'method', 'created_at']


class TransferReadSerializer(serializers.ModelSerializer):
    class Meta:
        model = Transfer
        fields = ['status', 'created_at']


class SimulatedPayoutReadSerializer(serializers.ModelSerializer):
    artisan_id = serializers.IntegerField(read_only=True)
    artisan_name = serializers.SerializerMethodField()
    order_reference = serializers.CharField(source='order.receipt', read_only=True)
    payout_amount = serializers.DecimalField(
        source='amount',
        max_digits=14,
        decimal_places=2,
        read_only=True,
    )
    earnings = serializers.DecimalField(
        source='amount',
        max_digits=14,
        decimal_places=2,
        read_only=True,
    )

    def get_artisan_name(self, obj):
        return obj.artisan.store_name or obj.artisan.user.username

    class Meta:
        model = SimulatedPayout
        fields = [
            'id',
            'artisan_id',
            'artisan_name',
            'order_reference',
            'gross_amount',
            'commission_amount',
            'earnings',
            'payout_amount',
            'currency',
            'status',
            'simulated_paid_at',
            'created_at',
            'updated_at',
        ]


class SimulatedPayoutStatusSerializer(serializers.Serializer):
    status = serializers.ChoiceField(choices=SimulatedPayout.Status.choices)


class RefundReadSerializer(serializers.ModelSerializer):
    class Meta:
        model = Refund
        fields = ['amount', 'status', 'created_at']


class FulfilmentStatusHistoryReadSerializer(serializers.ModelSerializer):
    class Meta:
        model = FulfilmentStatusHistory
        fields = ['status', 'changed_at']


class OrderItemReadSerializer(serializers.ModelSerializer):
    fulfilment_history = serializers.SerializerMethodField()

    def get_fulfilment_history(self, obj):
        return FulfilmentStatusHistoryReadSerializer(
            obj.fulfilment_history.all(),
            many=True,
        ).data

    class Meta:
        model = OrderItem
        fields = [
            'product_id',
            'product_name',
            'artisan_name',
            'quantity',
            'unit_price',
            'gross_amount',
            'fulfilment_status',
            'fulfilment_updated_at',
            'fulfilment_history',
        ]


class OrderReadSerializer(serializers.ModelSerializer):
    items = OrderItemReadSerializer(many=True, read_only=True)
    payments = PaymentReadSerializer(many=True, read_only=True)
    transfers = TransferReadSerializer(many=True, read_only=True)
    refunds = RefundReadSerializer(many=True, read_only=True)
    fulfilment_status = serializers.SerializerMethodField()
    fulfilment_updated_at = serializers.SerializerMethodField()

    def get_fulfilment_status(self, obj):
        statuses = list(obj.items.values_list('fulfilment_status', flat=True))
        if not statuses:
            return None
        ranks = {
            OrderItem.FulfilmentStatus.PENDING: 0,
            OrderItem.FulfilmentStatus.PROCESSING: 1,
            OrderItem.FulfilmentStatus.PACKED: 2,
            OrderItem.FulfilmentStatus.SHIPPED: 3,
            OrderItem.FulfilmentStatus.DELIVERED: 4,
        }
        return min(statuses, key=lambda value: ranks[value])

    def get_fulfilment_updated_at(self, obj):
        return obj.items.aggregate(
            latest_updated=Max('fulfilment_updated_at')
        )['latest_updated']

    class Meta:
        model = Order
        fields = [
            'id',
            'status',
            'currency',
            'subtotal',
            'total_amount',
            'created_at',
            'expires_at',
            'fulfilment_status',
            'fulfilment_updated_at',
            'items',
            'payments',
            'transfers',
            'refunds',
        ]


class ArtisanOrderItemReadSerializer(serializers.ModelSerializer):
    class Meta:
        model = OrderItem
        fields = [
            'id',
            'product_id',
            'product_name',
            'quantity',
            'unit_price',
            'gross_amount',
            'fulfilment_status',
            'fulfilment_updated_at',
        ]


class ArtisanOrderReadSerializer(serializers.ModelSerializer):
    items = serializers.SerializerMethodField()

    def get_items(self, obj):
        artisan = self.context['artisan']
        own_items = obj.items.filter(artisan=artisan)
        return ArtisanOrderItemReadSerializer(own_items, many=True).data

    class Meta:
        model = Order
        fields = [
            'id',
            'receipt',
            'status',
            'currency',
            'created_at',
            'items',
        ]


class ArtisanOrderItemFulfilmentStatusSerializer(serializers.Serializer):
    fulfilment_status = serializers.ChoiceField(
        choices=OrderItem.FulfilmentStatus.choices,
    )


class PaymentVerificationSerializer(serializers.Serializer):
    order_id = serializers.IntegerField(min_value=1)
    razorpay_order_id = serializers.CharField(max_length=64)
    razorpay_payment_id = serializers.CharField(max_length=64)
    razorpay_signature = serializers.CharField(max_length=256)


class RefundRequestSerializer(serializers.Serializer):
    amount = serializers.DecimalField(
        max_digits=14,
        decimal_places=2,
        min_value=Decimal('0.01'),
    )
    reason = serializers.CharField(max_length=255, required=False, allow_blank=True)
