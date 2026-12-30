
from django.urls import path
from .views import (
    ProfileView,
    RegisterView,
    ArtisanListAPIView,
    ArtisanDetailAPIView,
    LogoutView,
    csrf_cookie_view,
    WishlistView,
    WishlistDetailView,
    CustomRequestListCreateView,
    CustomRequestDetailView,
    CustomMessageCreateView,
    CartView,
    CartDetailView,
    PasswordResetRequestView,
    PasswordResetConfirmView,
)

urlpatterns = [
    path('csrf/', csrf_cookie_view, name='csrf-cookie'),
    path('profile/', ProfileView.as_view(), name='profile'),
    path('register/', RegisterView.as_view(), name='register'),
    path('logout/', LogoutView.as_view(), name='logout'),
    path('password-reset/', PasswordResetRequestView.as_view(), name='password-reset-request'),
    path('password-reset/confirm/', PasswordResetConfirmView.as_view(), name='password-reset-confirm'),
    path('wishlist/', WishlistView.as_view(), name='wishlist'),
    path('wishlist/<int:product_id>/', WishlistDetailView.as_view(), name='wishlist-detail'),
    path('cart/', CartView.as_view(), name='cart'),
    path('cart/<int:product_id>/', CartDetailView.as_view(), name='cart-detail'),
    path('custom-requests/', CustomRequestListCreateView.as_view(), name='custom-request-list-create'),
    path('custom-requests/<int:pk>/', CustomRequestDetailView.as_view(), name='custom-request-detail'),
    path('custom-requests/<int:pk>/messages/', CustomMessageCreateView.as_view(), name='custom-request-message-create'),
    path('artisans/', ArtisanListAPIView.as_view(), name='artisan-list'),
    path('artisans/<int:pk>/', ArtisanDetailAPIView.as_view(), name='artisan-detail'),
]
