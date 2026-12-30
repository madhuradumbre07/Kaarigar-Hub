from django.contrib import admin, messages
from django.db import transaction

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
from .services import PaymentServiceError, update_simulated_payout_status


@admin.register(ArtisanRouteAccount)
class ArtisanRouteAccountAdmin(admin.ModelAdmin):
    list_display = ['artisan', 'is_enabled', 'updated_at']
    list_filter = ['is_enabled']
    search_fields = ['artisan__user__username', 'artisan__store_name']


class OrderItemInline(admin.TabularInline):
    model = OrderItem
    extra = 0
    readonly_fields = [field.name for field in OrderItem._meta.fields]
    can_delete = False


@admin.register(Order)
class OrderAdmin(admin.ModelAdmin):
    list_display = ['receipt', 'buyer', 'status', 'total_amount', 'created_at']
    list_filter = ['status', 'created_at']
    search_fields = ['receipt', 'razorpay_order_id', 'buyer__user__username']
    readonly_fields = [field.name for field in Order._meta.fields]
    inlines = [OrderItemInline]


@admin.register(Payment)
class PaymentAdmin(admin.ModelAdmin):
    list_display = ['razorpay_payment_id', 'order', 'amount', 'status', 'created_at']
    list_filter = ['status']
    readonly_fields = [field.name for field in Payment._meta.fields]


@admin.register(Transfer)
class TransferAdmin(admin.ModelAdmin):
    list_display = ['order', 'artisan', 'amount', 'status', 'settlement_id']
    list_filter = ['status']
    readonly_fields = [field.name for field in Transfer._meta.fields]


@admin.register(SimulatedPayout)
class SimulatedPayoutAdmin(admin.ModelAdmin):
    list_display = [
        'order',
        'artisan',
        'gross_amount',
        'commission_amount',
        'amount',
        'status',
        'simulated_paid_at',
    ]
    list_filter = ['status', 'created_at']
    search_fields = ['order__receipt', 'artisan__user__username', 'artisan__store_name']
    readonly_fields = [field.name for field in SimulatedPayout._meta.fields]
    actions = [
        'mark_eligible',
        'mark_processing',
        'mark_simulated_paid',
        'mark_failed',
    ]

    def has_add_permission(self, request):
        return False

    def has_delete_permission(self, request, obj=None):
        return False

    def _apply_status(self, request, queryset, new_status):
        try:
            with transaction.atomic():
                for payout in queryset:
                    update_simulated_payout_status(payout.pk, new_status, request.user)
        except PaymentServiceError as exc:
            self.message_user(request, str(exc), level=messages.ERROR)
            return
        self.message_user(
            request,
            f'Selected payouts updated to {new_status.lower().replace("_", " ")}.',
            level=messages.SUCCESS,
        )

    def mark_eligible(self, request, queryset):
        self._apply_status(request, queryset, SimulatedPayout.Status.ELIGIBLE)
    mark_eligible.short_description = 'Mark selected payouts eligible'

    def mark_processing(self, request, queryset):
        self._apply_status(request, queryset, SimulatedPayout.Status.PROCESSING)
    mark_processing.short_description = 'Mark selected payouts processing'

    def mark_simulated_paid(self, request, queryset):
        self._apply_status(request, queryset, SimulatedPayout.Status.SIMULATED_PAID)
    mark_simulated_paid.short_description = 'Mark selected payouts simulated paid'

    def mark_failed(self, request, queryset):
        self._apply_status(request, queryset, SimulatedPayout.Status.FAILED)
    mark_failed.short_description = 'Mark selected payouts failed'


@admin.register(Refund)
class RefundAdmin(admin.ModelAdmin):
    list_display = ['order', 'amount', 'status', 'razorpay_refund_id', 'created_at']
    list_filter = ['status']
    readonly_fields = [field.name for field in Refund._meta.fields]


@admin.register(WebhookEvent)
class WebhookEventAdmin(admin.ModelAdmin):
    list_display = ['event_id', 'event_type', 'received_at', 'processed_at']
    readonly_fields = [field.name for field in WebhookEvent._meta.fields]
