import json

from django.db import IntegrityError, transaction
from django.views.decorators.csrf import csrf_exempt, csrf_protect
from django.utils.decorators import method_decorator
from rest_framework import status
from rest_framework.pagination import PageNumberPagination
from rest_framework.permissions import AllowAny, IsAdminUser, IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from users.models import UserProfile

from .models import Order, Payment, Refund, SimulatedPayout, WebhookEvent
from .serializers import (
    ArtisanOrderItemFulfilmentStatusSerializer,
    ArtisanOrderReadSerializer,
    OrderReadSerializer,
    PaymentVerificationSerializer,
    RefundRequestSerializer,
    SimulatedPayoutReadSerializer,
    SimulatedPayoutStatusSerializer,
)
from .services import (
    PaymentServiceError,
    checkout_order_payload,
    create_checkout_order,
    create_refund,
    process_webhook_event,
    update_simulated_payout_status,
    verify_checkout_payment,
    verify_webhook_signature,
    update_order_item_fulfilment_status,
    cancel_pending_order,
)


def _buyer_profile(request):
    try:
        profile = request.user.profile
    except UserProfile.DoesNotExist:
        return None
    return profile if profile.role == UserProfile.Role.BUYER else None


class BuyerOrderPagination(PageNumberPagination):
    page_size = 10
    page_size_query_param = 'page_size'
    max_page_size = 50


@method_decorator(csrf_protect, name='dispatch')
class CheckoutOrderView(APIView):
    permission_classes = [IsAuthenticated]
    throttle_scope = 'checkout'

    def get(self, request):
        buyer = _buyer_profile(request)
        if not buyer:
            return Response({'detail': 'Buyer access is required.'}, status=status.HTTP_403_FORBIDDEN)
        orders = Order.objects.filter(buyer=buyer).prefetch_related(
            'items',
            'payments',
            'transfers',
            'refunds',
        ).order_by('-created_at', '-id')
        paginator = BuyerOrderPagination()
        page = paginator.paginate_queryset(orders, request, view=self)
        return paginator.get_paginated_response(OrderReadSerializer(page, many=True).data)

    def post(self, request):
        buyer = _buyer_profile(request)
        if not buyer:
            return Response({'detail': 'Buyer access is required.'}, status=status.HTTP_403_FORBIDDEN)
        try:
            order = create_checkout_order(buyer, request.headers.get('Idempotency-Key', ''))
        except PaymentServiceError as exc:
            return Response({'detail': str(exc)}, status=exc.status_code)
        return Response(checkout_order_payload(order), status=status.HTTP_201_CREATED)


class OrderStatusView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request, order_id):
        buyer = _buyer_profile(request)
        if not buyer:
            return Response({'detail': 'Buyer access is required.'}, status=status.HTTP_403_FORBIDDEN)
        order = Order.objects.filter(pk=order_id, buyer=buyer).prefetch_related(
            'items',
            'payments',
            'transfers',
            'refunds',
        ).first()
        if not order:
            return Response({'detail': 'Order was not found.'}, status=status.HTTP_404_NOT_FOUND)
        return Response(OrderReadSerializer(order).data)


@method_decorator(csrf_protect, name='dispatch')
class CancelPendingOrderView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request, order_id):
        buyer = _buyer_profile(request)
        if not buyer:
            return Response({'detail': 'Buyer access is required.'}, status=status.HTTP_403_FORBIDDEN)
        order = (
            Order.objects.filter(pk=order_id, buyer=buyer)
            .prefetch_related('items')
            .first()
        )
        if not order:
            return Response({'detail': 'Order was not found.'}, status=status.HTTP_404_NOT_FOUND)
        try:
            cancel_pending_order(order, buyer)
        except PaymentServiceError as exc:
            return Response({'detail': str(exc)}, status=exc.status_code)
        except Order.DoesNotExist:
            return Response({'detail': 'Order was not found.'}, status=status.HTTP_404_NOT_FOUND)
        return Response(OrderReadSerializer(order).data)


class ArtisanPayoutHistoryView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        try:
            artisan = request.user.profile
        except UserProfile.DoesNotExist:
            return Response({'detail': 'Artisan access is required.'}, status=status.HTTP_403_FORBIDDEN)
        if artisan.role != UserProfile.Role.ARTISAN:
            return Response({'detail': 'Artisan access is required.'}, status=status.HTTP_403_FORBIDDEN)
        payouts = SimulatedPayout.objects.filter(artisan=artisan).select_related(
            'order',
            'artisan__user',
        )
        return Response(SimulatedPayoutReadSerializer(payouts, many=True).data)


def _artisan_profile(request):
    try:
        profile = request.user.profile
    except UserProfile.DoesNotExist:
        return None
    return profile if profile.role == UserProfile.Role.ARTISAN else None


class ArtisanOrderPagination(PageNumberPagination):
    page_size = 10
    page_size_query_param = 'page_size'
    max_page_size = 50


class ArtisanOrderListView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        artisan = _artisan_profile(request)
        if not artisan:
            return Response({'detail': 'Artisan access is required.'}, status=status.HTTP_403_FORBIDDEN)
        orders = (
            Order.objects.filter(items__artisan=artisan)
            .distinct()
            .prefetch_related('items')
            .order_by('-created_at', '-id')
        )
        paginator = ArtisanOrderPagination()
        page = paginator.paginate_queryset(orders, request, view=self)
        serializer = ArtisanOrderReadSerializer(
            page,
            many=True,
            context={'artisan': artisan},
        )
        return paginator.get_paginated_response(serializer.data)


class ArtisanOrderDetailView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request, order_id):
        artisan = _artisan_profile(request)
        if not artisan:
            return Response({'detail': 'Artisan access is required.'}, status=status.HTTP_403_FORBIDDEN)
        order = (
            Order.objects.filter(pk=order_id, items__artisan=artisan)
            .distinct()
            .prefetch_related('items')
            .first()
        )
        if not order:
            return Response({'detail': 'Order was not found.'}, status=status.HTTP_404_NOT_FOUND)
        return Response(
            ArtisanOrderReadSerializer(order, context={'artisan': artisan}).data
        )


@method_decorator(csrf_protect, name='dispatch')
class ArtisanOrderItemFulfilmentView(APIView):
    permission_classes = [IsAuthenticated]

    def patch(self, request, order_id, item_id):
        artisan = _artisan_profile(request)
        if not artisan:
            return Response({'detail': 'Artisan access is required.'}, status=status.HTTP_403_FORBIDDEN)
        item = (
            artisan.order_items
            .select_related('order')
            .filter(order_id=order_id, pk=item_id)
            .first()
        )
        if not item:
            return Response({'detail': 'Order item was not found.'}, status=status.HTTP_404_NOT_FOUND)
        serializer = ArtisanOrderItemFulfilmentStatusSerializer(data=request.data)
        if not serializer.is_valid():
            return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)
        try:
            update_order_item_fulfilment_status(
                item,
                serializer.validated_data['fulfilment_status'],
                request.user,
            )
        except PaymentServiceError as exc:
            return Response({'detail': str(exc)}, status=exc.status_code)
        return Response(
            ArtisanOrderReadSerializer(
                item.order,
                context={'artisan': artisan},
            ).data
        )


class AdminSimulatedPayoutListView(APIView):
    permission_classes = [IsAdminUser]

    def get(self, request):
        payouts = SimulatedPayout.objects.select_related(
            'order',
            'artisan__user',
        ).all()
        return Response(SimulatedPayoutReadSerializer(payouts, many=True).data)


@method_decorator(csrf_protect, name='dispatch')
class AdminSimulatedPayoutStatusView(APIView):
    permission_classes = [IsAdminUser]

    def patch(self, request, payout_id):
        serializer = SimulatedPayoutStatusSerializer(data=request.data)
        if not serializer.is_valid():
            return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)
        try:
            payout = update_simulated_payout_status(
                payout_id,
                serializer.validated_data['status'],
                request.user,
            )
        except SimulatedPayout.DoesNotExist:
            return Response({'detail': 'Simulated payout was not found.'}, status=status.HTTP_404_NOT_FOUND)
        except PaymentServiceError as exc:
            return Response({'detail': str(exc)}, status=exc.status_code)
        return Response(SimulatedPayoutReadSerializer(payout).data)


@method_decorator(csrf_protect, name='dispatch')
class PaymentVerificationView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request):
        buyer = _buyer_profile(request)
        if not buyer:
            return Response({'detail': 'Buyer access is required.'}, status=status.HTTP_403_FORBIDDEN)
        serializer = PaymentVerificationSerializer(data=request.data)
        if not serializer.is_valid():
            return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)
        try:
            order, payment = verify_checkout_payment(
                buyer,
                serializer.validated_data['order_id'],
                serializer.validated_data['razorpay_order_id'],
                serializer.validated_data['razorpay_payment_id'],
                serializer.validated_data['razorpay_signature'],
            )
        except PaymentServiceError as exc:
            return Response({'detail': str(exc)}, status=exc.status_code)
        result_status = (
            status.HTTP_200_OK
            if payment.status == Payment.Status.CAPTURED and order.status == Order.Status.PAID
            else status.HTTP_202_ACCEPTED
        )
        return Response({
            'order': OrderReadSerializer(order).data,
            'payment_status': payment.status,
        }, status=result_status)


@method_decorator(csrf_protect, name='dispatch')
class RefundCreateView(APIView):
    permission_classes = [IsAdminUser]
    throttle_scope = 'refund'

    def post(self, request, order_id):
        serializer = RefundRequestSerializer(data=request.data)
        if not serializer.is_valid():
            return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)
        order = Order.objects.filter(pk=order_id).first()
        if not order:
            return Response({'detail': 'Order was not found.'}, status=status.HTTP_404_NOT_FOUND)
        payment = order.payments.filter(status=Payment.Status.CAPTURED).order_by('-created_at').first()
        if not payment:
            return Response(
                {'detail': 'A captured payment is required before a refund.'},
                status=status.HTTP_409_CONFLICT,
            )
        try:
            refund = create_refund(
                order,
                payment,
                serializer.validated_data['amount'],
                request.headers.get('Idempotency-Key', ''),
                request.user,
                serializer.validated_data.get('reason', ''),
            )
        except PaymentServiceError as exc:
            return Response({'detail': str(exc)}, status=exc.status_code)
        return Response({
            'id': refund.pk,
            'amount': str(refund.amount),
            'status': refund.status,
            'razorpay_refund_id': refund.razorpay_refund_id,
        }, status=status.HTTP_202_ACCEPTED if refund.status == Refund.Status.PENDING else status.HTTP_200_OK)


@method_decorator(csrf_exempt, name='dispatch')
class RazorpayWebhookView(APIView):
    authentication_classes = []
    permission_classes = [AllowAny]

    def post(self, request):
        try:
            verify_webhook_signature(
                request.body,
                request.headers.get('X-Razorpay-Signature', ''),
            )
        except PaymentServiceError as exc:
            return Response({'detail': str(exc)}, status=exc.status_code)

        event_id = request.headers.get('X-Razorpay-Event-Id', '')
        if not event_id or len(event_id) > 128:
            return Response({'detail': 'A valid Razorpay event ID is required.'}, status=status.HTTP_400_BAD_REQUEST)
        try:
            payload = json.loads(request.body)
        except (json.JSONDecodeError, UnicodeDecodeError):
            return Response({'detail': 'Webhook body must be valid JSON.'}, status=status.HTTP_400_BAD_REQUEST)
        if not isinstance(payload, dict):
            return Response({'detail': 'Webhook body must be a JSON object.'}, status=status.HTTP_400_BAD_REQUEST)
        event_type = payload.get('event')
        if not isinstance(event_type, str) or not event_type:
            return Response({'detail': 'Webhook event type is missing.'}, status=status.HTTP_400_BAD_REQUEST)

        try:
            with transaction.atomic():
                created = process_webhook_event(event_id, event_type, payload)
        except IntegrityError:
            if WebhookEvent.objects.filter(event_id=event_id).exists():
                created = False
            else:
                raise
        except PaymentServiceError as exc:
            return Response({'detail': str(exc)}, status=exc.status_code)
        if not created:
            return Response({'status': 'duplicate'}, status=status.HTTP_200_OK)
        return Response({'status': 'accepted'}, status=status.HTTP_200_OK)
