
import uuid
import logging
import smtplib
import binascii

from django.contrib.auth import get_user_model
from django.contrib.auth.tokens import default_token_generator
from django.core.mail import send_mail
from django.core.mail.message import BadHeaderError
from django.db import IntegrityError, transaction
from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework.permissions import IsAuthenticated, AllowAny
from rest_framework.generics import CreateAPIView
from rest_framework.generics import get_object_or_404
from rest_framework import status
from rest_framework_simplejwt.tokens import RefreshToken
from rest_framework_simplejwt.exceptions import TokenError
from django.conf import settings
from django.utils.decorators import method_decorator
from django.views.decorators.csrf import csrf_protect, ensure_csrf_cookie
from django.http import JsonResponse
from django.utils.encoding import force_str
from django.utils.http import urlsafe_base64_decode, urlsafe_base64_encode
from google.auth.exceptions import GoogleAuthError
from google.auth.transport.requests import Request as GoogleRequest
from google.oauth2 import id_token

from .serializers import (
    RegisterSerializer,
    ArtisanSerializer,
    ArtisanDetailSerializer,
    EmailTokenSerializer,
    GoogleAuthSerializer,
    ProfileSerializer,
    ProfileUpdateSerializer,
    WishlistItemSerializer,
    CustomRequestSerializer,
    CustomRequestCreateSerializer,
    CustomMessageSerializer,
    CartItemSerializer,
    PasswordResetRequestSerializer,
    PasswordResetConfirmSerializer,
)
from .models import (
    UserProfile,
    WishlistItem,
    CustomRequest,
    CustomMessage,
    CartItem,
)
from products.models import Product

User = get_user_model()
logger = logging.getLogger(__name__)


def _session_response(user, access, refresh, remember, extra_data=None):
    try:
        role = user.profile.role
    except UserProfile.DoesNotExist:
        role = None
    response_data = {
        'access': access,
        'username': user.username,
        'role': role,
    }
    if extra_data:
        response_data.update(extra_data)
    response = Response(response_data)
    response.set_cookie(
        'refresh_token',
        refresh,
        max_age=60 * 60 * 24 if remember else None,
        httponly=True,
        secure=settings.SECURE_COOKIES,
        samesite='Lax',
    )
    if remember:
        response.set_cookie(
            'remember_refresh',
            '1',
            max_age=60 * 60 * 24,
            httponly=True,
            secure=settings.SECURE_COOKIES,
            samesite='Lax',
        )
    else:
        response.delete_cookie('remember_refresh', samesite='Lax')
    return response


class ProfileView(APIView):

    permission_classes = [IsAuthenticated]

    def get(self, request):
        profile = UserProfile.objects.select_related('user').filter(
            user=request.user
        ).first()
        if profile is None:
            if request.user.is_staff:
                return Response({
                    'id': None,
                    'username': request.user.username,
                    'email': request.user.email,
                    'role': None,
                    'is_staff': True,
                })
            return Response({'detail': 'Not found.'}, status=status.HTTP_404_NOT_FOUND)
        return Response(ProfileSerializer(profile).data)

    def patch(self, request):
        profile = get_object_or_404(
            UserProfile.objects.select_related('user'),
            user=request.user
        )
        serializer = ProfileUpdateSerializer(
            profile,
            data=request.data,
            partial=True
        )
        serializer.is_valid(raise_exception=True)
        serializer.save()
        return Response(ProfileSerializer(profile).data)


@ensure_csrf_cookie
def csrf_cookie_view(request):
    return JsonResponse({
        'detail': 'CSRF cookie set.',
        'has_refresh_cookie': bool(request.COOKIES.get('refresh_token')),
    })


@method_decorator(csrf_protect, name='dispatch')
class EmailTokenView(APIView):
    permission_classes = [AllowAny]
    throttle_scope = 'auth'

    def post(self, request):
        serializer = EmailTokenSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        remember = serializer.validated_data['remember']
        return _session_response(
            serializer.validated_data['user'],
            serializer.validated_data['access'],
            serializer.validated_data['refresh'],
            remember,
        )


@method_decorator(csrf_protect, name='dispatch')
class GoogleAuthView(APIView):
    permission_classes = [AllowAny]
    throttle_scope = 'auth'

    def post(self, request):
        serializer = GoogleAuthSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        client_id = getattr(settings, 'GOOGLE_CLIENT_ID', '')
        if not client_id:
            return Response(
                {'detail': 'Google authentication is not configured.'},
                status=status.HTTP_503_SERVICE_UNAVAILABLE
            )

        try:
            claims = id_token.verify_oauth2_token(
                serializer.validated_data['credential'],
                GoogleRequest(),
                audience=client_id,
            )
        except (ValueError, GoogleAuthError):
            return Response(
                {'detail': 'Google credential is invalid or expired.'},
                status=status.HTTP_401_UNAUTHORIZED
            )

        email = claims.get('email')
        google_sub = claims.get('sub')
        if claims.get('email_verified') is not True or not email or not google_sub:
            return Response(
                {'detail': 'Google must provide a verified email and account identifier.'},
                status=status.HTTP_401_UNAUTHORIZED
            )

        profile = UserProfile.objects.select_related('user').filter(
            google_sub=google_sub
        ).first()
        is_new = False

        if profile is not None:
            user = profile.user
            if not user.is_active:
                return Response(
                    {'detail': 'This account is inactive.'},
                    status=status.HTTP_403_FORBIDDEN
                )
        else:
            if User.objects.filter(email__iexact=email).exists():
                return Response(
                    {
                        'detail': (
                            'An account already uses this email. Sign in with that '
                            'account first; Google sign-in will not link accounts automatically.'
                        )
                    },
                    status=status.HTTP_409_CONFLICT
                )

            try:
                with transaction.atomic():
                    user = User.objects.create_user(
                        username=f'google_{uuid.uuid4().hex}',
                        email=email,
                    )
                    profile = UserProfile.objects.create(
                        user=user,
                        role=serializer.validated_data['role'],
                        google_sub=google_sub,
                    )
                is_new = True
            except IntegrityError:
                profile = UserProfile.objects.select_related('user').filter(
                    google_sub=google_sub
                ).first()
                if profile is None:
                    return Response(
                        {
                            'detail': (
                                'An account already uses this email. Sign in with that '
                                'account before using Google.'
                            )
                        },
                        status=status.HTTP_409_CONFLICT
                    )
                user = profile.user

        refresh = RefreshToken.for_user(user)
        return _session_response(
            user,
            str(refresh.access_token),
            str(refresh),
            serializer.validated_data['remember'],
            {'is_new': is_new},
        )


@method_decorator(csrf_protect, name='dispatch')
class TokenRefreshCookieView(APIView):
    permission_classes = [AllowAny]

    def post(self, request):
        refresh_token = request.COOKIES.get('refresh_token')
        if not refresh_token:
            return Response(
                {'detail': 'Refresh session is missing.'},
                status=status.HTTP_401_UNAUTHORIZED
            )

        try:
            refresh = RefreshToken(refresh_token)
            access = str(refresh.access_token)
        except TokenError:
            response = Response(
                {'detail': 'Refresh session is invalid or expired.'},
                status=status.HTTP_401_UNAUTHORIZED
            )
            response.delete_cookie('refresh_token', samesite='Lax')
            response.delete_cookie('remember_refresh', samesite='Lax')
            return response

        response = Response({'access': access})
        remember = request.COOKIES.get('remember_refresh') == '1'
        response.set_cookie(
            'refresh_token',
            str(refresh),
            max_age=60 * 60 * 24 if remember else None,
            httponly=True,
            secure=settings.SECURE_COOKIES,
            samesite='Lax',
        )
        return response


@method_decorator(csrf_protect, name='dispatch')
class PasswordResetRequestView(APIView):
    permission_classes = [AllowAny]
    throttle_scope = 'password_reset'

    def post(self, request):
        serializer = PasswordResetRequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        email = serializer.validated_data['email'].strip()
        user = get_user_model().objects.filter(
            email__iexact=email,
            is_active=True,
        ).first()
        if user:
            uid = urlsafe_base64_encode(str(user.pk).encode())
            token = default_token_generator.make_token(user)
            reset_url = (
                f"{settings.PASSWORD_RESET_URL.rstrip('/')}/{uid}/{token}/"
            )
            try:
                send_mail(
                    subject='Kaarigar Hub password reset',
                    message=(
                        'Use the following link to reset your Kaarigar Hub password:\n\n'
                        f'{reset_url}\n\n'
                        'This link expires automatically and can only be used once.'
                    ),
                    from_email=settings.DEFAULT_FROM_EMAIL,
                    recipient_list=[user.email],
                    fail_silently=False,
                )
            except (OSError, smtplib.SMTPException, BadHeaderError):
                logger.error(
                    'Password reset email delivery failed for user id %s.',
                    user.pk,
                )
        return Response({
            'detail': (
                'If the account exists and email delivery is configured, '
                'password reset instructions will be sent.'
            )
        })


@method_decorator(csrf_protect, name='dispatch')
class PasswordResetConfirmView(APIView):
    permission_classes = [AllowAny]
    throttle_scope = 'password_reset'

    def post(self, request):
        serializer = PasswordResetConfirmSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            uid = force_str(urlsafe_base64_decode(serializer.validated_data['uid']))
            user = get_user_model().objects.get(pk=uid, is_active=True)
        except (
            TypeError,
            ValueError,
            OverflowError,
            UnicodeDecodeError,
            binascii.Error,
            get_user_model().DoesNotExist,
        ):
            return Response(
                {'detail': 'This password reset link is invalid or expired.'},
                status=status.HTTP_400_BAD_REQUEST,
            )
        if not default_token_generator.check_token(
            user,
            serializer.validated_data['token'],
        ):
            return Response(
                {'detail': 'This password reset link is invalid or expired.'},
                status=status.HTTP_400_BAD_REQUEST,
            )
        user.set_password(serializer.validated_data['password'])
        user.save(update_fields=['password'])
        return Response({'detail': 'Your password has been reset.'})


@method_decorator(csrf_protect, name='dispatch')
class LogoutView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request):
        response = Response({'detail': 'Logged out.'})
        response.delete_cookie('refresh_token', samesite='Lax')
        response.delete_cookie('remember_refresh', samesite='Lax')
        return response


class WishlistView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        profile = get_object_or_404(UserProfile, user=request.user)
        if profile.role != UserProfile.Role.BUYER:
            return Response(
                {'detail': 'Buyer account required.'},
                status=status.HTTP_403_FORBIDDEN
            )

        items = WishlistItem.objects.filter(
            buyer=profile
        ).select_related(
            'product',
            'product__category',
            'product__artisan',
            'product__artisan__user'
        )
        return Response(WishlistItemSerializer(items, many=True).data)

    def post(self, request):
        profile = get_object_or_404(UserProfile, user=request.user)
        if profile.role != UserProfile.Role.BUYER:
            return Response(
                {'detail': 'Buyer account required.'},
                status=status.HTTP_403_FORBIDDEN
            )

        product_id = request.data.get('product') or request.data.get('product_id')
        product = get_object_or_404(Product, pk=product_id)
        item, created = WishlistItem.objects.get_or_create(
            buyer=profile,
            product=product
        )
        return Response(
            WishlistItemSerializer(item).data,
            status=status.HTTP_201_CREATED if created else status.HTTP_200_OK
        )


class WishlistDetailView(APIView):
    permission_classes = [IsAuthenticated]

    def delete(self, request, product_id):
        profile = get_object_or_404(UserProfile, user=request.user)
        if profile.role != UserProfile.Role.BUYER:
            return Response(
                {'detail': 'Buyer account required.'},
                status=status.HTTP_403_FORBIDDEN
            )

        item = get_object_or_404(
            WishlistItem,
            buyer=profile,
            product_id=product_id
        )
        item.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


class CartView(APIView):
    permission_classes = [IsAuthenticated]

    def get_buyer(self, request):
        profile = get_object_or_404(UserProfile, user=request.user)
        if profile.role != UserProfile.Role.BUYER:
            return None
        return profile

    def get(self, request):
        profile = self.get_buyer(request)
        if profile is None:
            return Response(
                {'detail': 'Buyer account required.'},
                status=status.HTTP_403_FORBIDDEN
            )

        items = CartItem.objects.filter(
            buyer=profile
        ).select_related(
            'product',
            'product__category',
            'product__artisan',
            'product__artisan__user'
        )
        serialized_items = CartItemSerializer(items, many=True).data
        total = sum(
            (item.product.price * item.quantity for item in items),
            0
        )
        return Response({
            'items': serialized_items,
            'total': str(total),
        })

    def post(self, request):
        profile = self.get_buyer(request)
        if profile is None:
            return Response(
                {'detail': 'Buyer account required.'},
                status=status.HTTP_403_FORBIDDEN
            )

        product_id = request.data.get('product') or request.data.get('product_id')
        product = get_object_or_404(Product, pk=product_id)
        try:
            requested_quantity = int(request.data.get('quantity', 1))
        except (TypeError, ValueError):
            return Response(
                {'detail': 'Quantity must be a positive whole number.'},
                status=status.HTTP_400_BAD_REQUEST
            )
        if requested_quantity < 1:
            return Response(
                {'detail': 'Quantity must be at least 1.'},
                status=status.HTTP_400_BAD_REQUEST
            )
        if product.stock < requested_quantity:
            return Response(
                {'detail': f'Only {product.stock} item(s) are available.'},
                status=status.HTTP_400_BAD_REQUEST
            )

        item, created = CartItem.objects.get_or_create(
            buyer=profile,
            product=product,
            defaults={'quantity': requested_quantity}
        )
        if not created:
            item.quantity += requested_quantity
            if item.quantity > product.stock:
                return Response(
                    {'detail': f'Only {product.stock} item(s) are available.'},
                    status=status.HTTP_400_BAD_REQUEST
                )
            item.save(update_fields=['quantity', 'updated_at'])

        return Response(
            CartItemSerializer(item).data,
            status=status.HTTP_201_CREATED if created else status.HTTP_200_OK
        )


class CartDetailView(APIView):
    permission_classes = [IsAuthenticated]

    def get_buyer(self, request):
        profile = get_object_or_404(UserProfile, user=request.user)
        if profile.role != UserProfile.Role.BUYER:
            return None
        return profile

    def patch(self, request, product_id):
        profile = self.get_buyer(request)
        if profile is None:
            return Response(
                {'detail': 'Buyer account required.'},
                status=status.HTTP_403_FORBIDDEN
            )

        item = get_object_or_404(
            CartItem.objects.select_related('product'),
            buyer=profile,
            product_id=product_id
        )
        try:
            quantity = int(request.data.get('quantity'))
        except (TypeError, ValueError):
            return Response(
                {'detail': 'Quantity must be a positive whole number.'},
                status=status.HTTP_400_BAD_REQUEST
            )
        if quantity < 1:
            return Response(
                {'detail': 'Quantity must be at least 1.'},
                status=status.HTTP_400_BAD_REQUEST
            )
        if quantity > item.product.stock:
            return Response(
                {'detail': f'Only {item.product.stock} item(s) are available.'},
                status=status.HTTP_400_BAD_REQUEST
            )

        item.quantity = quantity
        item.save(update_fields=['quantity', 'updated_at'])
        return Response(CartItemSerializer(item).data)

    def delete(self, request, product_id):
        profile = self.get_buyer(request)
        if profile is None:
            return Response(
                {'detail': 'Buyer account required.'},
                status=status.HTTP_403_FORBIDDEN
            )

        item = get_object_or_404(
            CartItem,
            buyer=profile,
            product_id=product_id
        )
        item.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


class CustomRequestListCreateView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        profile = get_object_or_404(UserProfile, user=request.user)
        if profile.role == UserProfile.Role.BUYER:
            requests = CustomRequest.objects.filter(buyer=profile)
        elif profile.role == UserProfile.Role.ARTISAN:
            requests = CustomRequest.objects.filter(artisan=profile)
        else:
            return Response(
                {'detail': 'Buyer or artisan account required.'},
                status=status.HTTP_403_FORBIDDEN
            )

        requests = requests.select_related(
            'buyer',
            'buyer__user',
            'artisan',
            'artisan__user'
        ).prefetch_related('messages')
        return Response(
            CustomRequestSerializer(
                requests,
                many=True,
                context={'request': request}
            ).data
        )

    def post(self, request):
        profile = get_object_or_404(UserProfile, user=request.user)
        if profile.role != UserProfile.Role.BUYER:
            return Response(
                {'detail': 'Buyer account required.'},
                status=status.HTTP_403_FORBIDDEN
            )

        serializer = CustomRequestCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        custom_request = serializer.save(
            buyer=profile
        )

        CustomMessage.objects.create(
            request=custom_request,
            sender=profile,
            body=custom_request.description,
            is_read=False
        )
        return Response(
            CustomRequestSerializer(
                custom_request,
                context={'request': request}
            ).data,
            status=status.HTTP_201_CREATED
        )


class CustomRequestDetailView(APIView):
    permission_classes = [IsAuthenticated]

    def get_request(self, request, pk):
        profile = get_object_or_404(UserProfile, user=request.user)
        custom_request = get_object_or_404(
            CustomRequest.objects.select_related(
                'buyer',
                'buyer__user',
                'artisan',
                'artisan__user'
            ).prefetch_related('messages'),
            pk=pk
        )
        if custom_request.buyer_id != profile.id and custom_request.artisan_id != profile.id:
            return None, None
        return profile, custom_request

    def get(self, request, pk):
        profile, custom_request = self.get_request(request, pk)
        if custom_request is None:
            return Response(
                {'detail': 'Custom request not found.'},
                status=status.HTTP_404_NOT_FOUND
            )

        CustomMessage.objects.filter(
            request=custom_request
        ).exclude(sender=profile).update(is_read=True)
        return Response(
            CustomRequestSerializer(
                custom_request,
                context={'request': request}
            ).data
        )

    def patch(self, request, pk):
        profile, custom_request = self.get_request(request, pk)
        if custom_request is None:
            return Response(
                {'detail': 'Custom request not found.'},
                status=status.HTTP_404_NOT_FOUND
            )
        if profile.role != UserProfile.Role.ARTISAN or custom_request.artisan_id != profile.id:
            return Response(
                {'detail': 'Only the assigned artisan can change request status.'},
                status=status.HTTP_403_FORBIDDEN
            )

        status_value = request.data.get('status')
        allowed_statuses = {
            choice[0] for choice in CustomRequest.Status.choices
        }
        if status_value not in allowed_statuses:
            return Response(
                {'detail': 'Invalid request status.'},
                status=status.HTTP_400_BAD_REQUEST
            )

        custom_request.status = status_value
        custom_request.save(update_fields=['status', 'updated_at'])
        return Response(
            CustomRequestSerializer(
                custom_request,
                context={'request': request}
            ).data
        )


class CustomMessageCreateView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request, pk):
        profile = get_object_or_404(UserProfile, user=request.user)
        custom_request = get_object_or_404(
            CustomRequest.objects.select_related(
                'buyer',
                'artisan'
            ),
            pk=pk
        )
        if custom_request.buyer_id != profile.id and custom_request.artisan_id != profile.id:
            return Response(
                {'detail': 'Custom request not found.'},
                status=status.HTTP_404_NOT_FOUND
            )
        if custom_request.status in {
            CustomRequest.Status.DECLINED,
            CustomRequest.Status.COMPLETED,
        }:
            return Response(
                {'detail': 'This request is closed to new messages.'},
                status=status.HTTP_400_BAD_REQUEST
            )

        body = str(request.data.get('body', '')).strip()
        if not body:
            return Response(
                {'detail': 'Message body is required.'},
                status=status.HTTP_400_BAD_REQUEST
            )

        message = CustomMessage.objects.create(
            request=custom_request,
            sender=profile,
            body=body,
            is_read=False
        )
        custom_request.save(update_fields=['updated_at'])
        return Response(
            CustomMessageSerializer(message).data,
            status=status.HTTP_201_CREATED
        )


class RegisterView(CreateAPIView):

    serializer_class = RegisterSerializer
    permission_classes = [AllowAny]
    throttle_scope = 'auth'


class ArtisanListAPIView(APIView):

    permission_classes = [AllowAny]

    def get(self, request):

        artisans = UserProfile.objects.filter(
            role=UserProfile.Role.ARTISAN
        ).filter(
            is_public=True
        ).select_related('user').exclude(
            store_name=''
        ).exclude(
            location=''
        ).exclude(
            bio=''
        ).exclude(
            craft_specialisation=''
        )

        serializer = ArtisanSerializer(artisans, many=True)

        return Response(serializer.data)


class ArtisanDetailAPIView(APIView):

    permission_classes = [AllowAny]

    def get(self, request, pk):

        artisan = get_object_or_404(
            UserProfile.objects.select_related('user').prefetch_related(
                'products__category'
            ).filter(is_public=True).exclude(store_name='').exclude(location='').exclude(
                bio=''
            ).exclude(craft_specialisation=''),
            pk=pk,
            role=UserProfile.Role.ARTISAN
        )

        serializer = ArtisanDetailSerializer(artisan)

        return Response(serializer.data)
