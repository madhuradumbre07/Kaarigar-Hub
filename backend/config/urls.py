
from django.contrib import admin
from django.urls import path, include
from django.conf import settings
from django.conf.urls.static import static

from config.admin_dashboard import AdminDashboardView
from users.views import EmailTokenView, GoogleAuthView, TokenRefreshCookieView

urlpatterns = [
    path('admin/', admin.site.urls),

    # JWT Authentication
    path('api/token/', EmailTokenView.as_view(), name='token_obtain_pair'),
    path('api/token/google/', GoogleAuthView.as_view(), name='google_auth'),
    path('api/token/refresh/', TokenRefreshCookieView.as_view(), name='token_refresh'),

    # User APIs
    path('api/users/', include('users.urls')),

    # Product APIs
    path('api/products/', include('products.urls')),

    # Marketplace payments
    path('api/payments/', include('payments.urls')),
    path('api/admin/dashboard/', AdminDashboardView.as_view(), name='admin-dashboard'),
]

# Serve uploaded media files during development
if settings.DEBUG:
    urlpatterns += static(
        settings.MEDIA_URL,
        document_root=settings.MEDIA_ROOT
    )
