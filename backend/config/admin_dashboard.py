from decimal import Decimal

from django.contrib.auth import get_user_model
from django.db.models import Prefetch, Q
from rest_framework import serializers, status
from rest_framework.pagination import PageNumberPagination
from rest_framework.permissions import IsAdminUser
from rest_framework.response import Response
from rest_framework.views import APIView

from payments.models import Order, OrderItem, Payment, Refund, SimulatedPayout
from products.models import Category, Product
from users.models import CustomRequest, UserProfile


User = get_user_model()


class AdminDashboardPagination(PageNumberPagination):
    page_size = 20
    page_size_query_param = 'page_size'
    max_page_size = 100


class AdminUserSerializer(serializers.ModelSerializer):
    username = serializers.CharField(source='user.username', read_only=True)
    email = serializers.EmailField(source='user.email', read_only=True)
    is_active = serializers.BooleanField(source='user.is_active', read_only=True)
    joined_at = serializers.DateTimeField(source='user.date_joined', read_only=True)

    class Meta:
        model = UserProfile
        fields = ['id', 'username', 'email', 'role', 'is_active', 'store_name', 'joined_at']


class AdminProductSerializer(serializers.ModelSerializer):
    category_name = serializers.CharField(source='category.name', read_only=True)
    artisan_name = serializers.SerializerMethodField()
    listing_status = serializers.SerializerMethodField()
    availability = serializers.SerializerMethodField()

    class Meta:
        model = Product
        fields = [
            'id',
            'name',
            'price',
            'stock',
            'category_name',
            'artisan_name',
            'listing_status',
            'availability',
            'created_at',
        ]

    def get_artisan_name(self, obj):
        if not obj.artisan:
            return 'Unassigned'
        return obj.artisan.store_name.strip() or obj.artisan.user.username

    def get_listing_status(self, obj):
        return 'PUBLIC'

    def get_availability(self, obj):
        return 'IN_STOCK' if obj.stock > 0 else 'OUT_OF_STOCK'


class AdminOrderItemSerializer(serializers.ModelSerializer):
    class Meta:
        model = OrderItem
        fields = [
            'product_name',
            'artisan_name',
            'quantity',
            'unit_price',
            'gross_amount',
        ]


class AdminOrderSerializer(serializers.ModelSerializer):
    reference = serializers.CharField(source='receipt', read_only=True)
    buyer_name = serializers.CharField(source='buyer.user.username', read_only=True)
    items = AdminOrderItemSerializer(many=True, read_only=True)
    refundable_amount = serializers.SerializerMethodField()
    has_captured_payment = serializers.SerializerMethodField()

    class Meta:
        model = Order
        fields = [
            'id',
            'reference',
            'buyer_name',
            'status',
            'currency',
            'subtotal',
            'total_amount',
            'created_at',
            'items',
            'refundable_amount',
            'has_captured_payment',
        ]

    def get_refundable_amount(self, obj):
        reserved = sum(
            (refund.amount for refund in obj.refunds.all() if refund.status != Refund.Status.FAILED),
            Decimal('0.00'),
        )
        return max(obj.total_amount - reserved, Decimal('0.00'))

    def get_has_captured_payment(self, obj):
        return any(payment.status == Payment.Status.CAPTURED for payment in obj.payments.all())


class AdminPaymentSerializer(serializers.ModelSerializer):
    order_reference = serializers.CharField(source='order.receipt', read_only=True)
    buyer_name = serializers.CharField(source='order.buyer.user.username', read_only=True)
    transaction_id = serializers.CharField(source='razorpay_payment_id', read_only=True)

    class Meta:
        model = Payment
        fields = [
            'id',
            'transaction_id',
            'order_reference',
            'buyer_name',
            'amount',
            'currency',
            'status',
            'method',
            'created_at',
        ]


class AdminRefundSerializer(serializers.ModelSerializer):
    order_reference = serializers.CharField(source='order.receipt', read_only=True)
    transaction_id = serializers.CharField(source='razorpay_refund_id', read_only=True)

    class Meta:
        model = Refund
        fields = [
            'id',
            'order_reference',
            'transaction_id',
            'amount',
            'status',
            'reason',
            'created_at',
        ]


class AdminCustomRequestSerializer(serializers.ModelSerializer):
    buyer_name = serializers.CharField(source='buyer.user.username', read_only=True)
    artisan_name = serializers.SerializerMethodField()

    class Meta:
        model = CustomRequest
        fields = [
            'id',
            'title',
            'description',
            'buyer_name',
            'artisan_name',
            'preferred_budget',
            'quantity',
            'occasion',
            'status',
            'created_at',
            'updated_at',
        ]

    def get_artisan_name(self, obj):
        return obj.artisan.store_name.strip() or obj.artisan.user.username


class AdminDashboardView(APIView):
    permission_classes = [IsAdminUser]
    pagination_class = AdminDashboardPagination

    def get(self, request):
        section = request.query_params.get('section', 'overview')
        if section == 'overview':
            return Response({
                'section': section,
                'stats': {
                    'buyers': UserProfile.objects.filter(role=UserProfile.Role.BUYER).count(),
                    'artisans': UserProfile.objects.filter(role=UserProfile.Role.ARTISAN).count(),
                    'products': Product.objects.count(),
                    'categories': Category.objects.count(),
                    'orders': Order.objects.count(),
                    'payments': Payment.objects.count(),
                    'simulated_payouts': SimulatedPayout.objects.count(),
                    'refunds': Refund.objects.count(),
                    'custom_requests': CustomRequest.objects.count(),
                },
            })

        datasets = {
            'users': (
                UserProfile.objects.select_related('user').order_by('-user__date_joined', '-id'),
                AdminUserSerializer,
            ),
            'products': (
                Product.objects.select_related('category', 'artisan', 'artisan__user')
                .order_by('-created_at', '-id'),
                AdminProductSerializer,
            ),
            'orders': (
                Order.objects.select_related('buyer', 'buyer__user')
                .prefetch_related(
                    Prefetch('items', queryset=OrderItem.objects.order_by('id')),
                    'payments',
                    'refunds',
                )
                .order_by('-created_at', '-id'),
                AdminOrderSerializer,
            ),
            'payments': (
                Payment.objects.select_related('order', 'order__buyer', 'order__buyer__user')
                .order_by('-created_at', '-id'),
                AdminPaymentSerializer,
            ),
            'refunds': (
                Refund.objects.select_related('order').order_by('-created_at', '-id'),
                AdminRefundSerializer,
            ),
            'requests': (
                CustomRequest.objects.select_related(
                    'buyer',
                    'buyer__user',
                    'artisan',
                    'artisan__user',
                ).order_by('-updated_at', '-id'),
                AdminCustomRequestSerializer,
            ),
        }
        dataset = datasets.get(section)
        if dataset is None:
            return Response(
                {'detail': 'Unknown dashboard section.'},
                status=status.HTTP_400_BAD_REQUEST,
            )

        queryset, serializer_class = dataset
        search = request.query_params.get('search', '').strip()
        if search:
            search_filters = {
                'users': Q(user__username__icontains=search)
                | Q(user__email__icontains=search)
                | Q(store_name__icontains=search),
                'products': Q(name__icontains=search)
                | Q(category__name__icontains=search)
                | Q(artisan__store_name__icontains=search)
                | Q(artisan__user__username__icontains=search),
                'orders': Q(receipt__icontains=search)
                | Q(buyer__user__username__icontains=search)
                | Q(items__product_name__icontains=search),
                'payments': Q(razorpay_payment_id__icontains=search)
                | Q(order__receipt__icontains=search)
                | Q(order__buyer__user__username__icontains=search),
                'refunds': Q(razorpay_refund_id__icontains=search)
                | Q(order__receipt__icontains=search)
                | Q(reason__icontains=search),
                'requests': Q(title__icontains=search)
                | Q(buyer__user__username__icontains=search)
                | Q(artisan__store_name__icontains=search)
                | Q(artisan__user__username__icontains=search),
            }
            queryset = queryset.filter(search_filters[section]).distinct()

        role = request.query_params.get('role')
        if section == 'users' and role:
            if role not in UserProfile.Role.values:
                return Response(
                    {'detail': 'Unknown user role.'},
                    status=status.HTTP_400_BAD_REQUEST,
                )
            queryset = queryset.filter(role=role)

        state = request.query_params.get('status')
        if section in {'orders', 'payments', 'refunds', 'requests'} and state:
            model_by_section = {
                'orders': Order,
                'payments': Payment,
                'refunds': Refund,
                'requests': CustomRequest,
            }
            valid_states = {choice[0] for choice in model_by_section[section].Status.choices}
            if state not in valid_states:
                return Response(
                    {'detail': 'Unknown status filter.'},
                    status=status.HTTP_400_BAD_REQUEST,
                )
            queryset = queryset.filter(status=state)

        paginator = self.pagination_class()
        page = paginator.paginate_queryset(queryset, request, view=self)
        response = paginator.get_paginated_response(serializer_class(page, many=True).data)
        response.data['section'] = section
        if section == 'products':
            response.data['categories'] = list(
                Category.objects.order_by('name').values('id', 'name')
            )
        return response
