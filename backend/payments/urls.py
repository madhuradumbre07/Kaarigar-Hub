from django.urls import path

from .views import (
    AdminSimulatedPayoutListView,
    AdminSimulatedPayoutStatusView,
    ArtisanOrderDetailView,
    ArtisanOrderItemFulfilmentView,
    ArtisanOrderListView,
    ArtisanPayoutHistoryView,
    CheckoutOrderView,
    OrderStatusView,
    PaymentVerificationView,
    RazorpayWebhookView,
    RefundCreateView,
    CancelPendingOrderView,
)

urlpatterns = [
    path('orders/', CheckoutOrderView.as_view(), name='checkout-order'),
    path('orders/<int:order_id>/', OrderStatusView.as_view(), name='order-status'),
    path('orders/<int:order_id>/cancel/', CancelPendingOrderView.as_view(), name='cancel-pending-order'),
    path('orders/<int:order_id>/refunds/', RefundCreateView.as_view(), name='order-refund'),
    path('artisan/orders/', ArtisanOrderListView.as_view(), name='artisan-order-list'),
    path('artisan/orders/<int:order_id>/', ArtisanOrderDetailView.as_view(), name='artisan-order-detail'),
    path(
        'artisan/orders/<int:order_id>/items/<int:item_id>/fulfilment/',
        ArtisanOrderItemFulfilmentView.as_view(),
        name='artisan-order-item-fulfilment',
    ),
    path('artisan/payouts/', ArtisanPayoutHistoryView.as_view(), name='artisan-payout-history'),
    path('admin/payouts/', AdminSimulatedPayoutListView.as_view(), name='admin-simulated-payout-list'),
    path(
        'admin/payouts/<int:payout_id>/',
        AdminSimulatedPayoutStatusView.as_view(),
        name='admin-simulated-payout-status',
    ),
    path('verify/', PaymentVerificationView.as_view(), name='payment-verify'),
    path('webhook/', RazorpayWebhookView.as_view(), name='razorpay-webhook'),
]
