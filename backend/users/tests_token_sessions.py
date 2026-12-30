from django.conf import settings
from django.contrib.auth import get_user_model
from django.test import TestCase, override_settings
from rest_framework.test import APIClient
from rest_framework_simplejwt.tokens import AccessToken, RefreshToken

from users.models import UserProfile

User = get_user_model()


class TokenSessionTests(TestCase):
    def test_csrf_bootstrap_reports_refresh_cookie_presence(self):
        client = APIClient()

        anonymous_response = client.get('/api/users/csrf/')
        self.assertFalse(anonymous_response.json()['has_refresh_cookie'])

        client.cookies['refresh_token'] = 'opaque-refresh-cookie'
        authenticated_response = client.get('/api/users/csrf/')
        self.assertTrue(authenticated_response.json()['has_refresh_cookie'])

    def test_invalid_refresh_clears_refresh_cookies(self):
        client = APIClient(enforce_csrf_checks=True)
        csrf_response = client.get('/api/users/csrf/')
        client.cookies['refresh_token'] = 'expired-refresh-token'
        client.cookies['remember_refresh'] = '1'
        client.credentials(
            HTTP_X_CSRFTOKEN=csrf_response.cookies['csrftoken'].value
        )

        response = client.post('/api/token/refresh/')

        self.assertEqual(response.status_code, 401)
        self.assertEqual(str(response.cookies['refresh_token']['max-age']), '0')
        self.assertEqual(str(response.cookies['remember_refresh']['max-age']), '0')

    def test_valid_refresh_preserves_cookie_security_and_remember_settings(self):
        user = User.objects.create_user(
            username='refresh-user',
            email='refresh-user@example.com',
            password='safe-password-123',
        )
        UserProfile.objects.create(user=user, role=UserProfile.Role.BUYER)
        client = APIClient(enforce_csrf_checks=True)
        csrf_response = client.get('/api/users/csrf/')
        client.cookies['refresh_token'] = str(RefreshToken.for_user(user))
        client.cookies['remember_refresh'] = '1'
        client.credentials(
            HTTP_X_CSRFTOKEN=csrf_response.cookies['csrftoken'].value
        )

        response = client.post('/api/token/refresh/')

        refresh_cookie = response.cookies['refresh_token']
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.data['access'])
        self.assertTrue(refresh_cookie['httponly'])
        self.assertEqual(bool(refresh_cookie['secure']), settings.SECURE_COOKIES)
        self.assertEqual(refresh_cookie['samesite'], 'Lax')
        self.assertEqual(refresh_cookie['path'], '/')
        self.assertEqual(str(refresh_cookie['max-age']), str(60 * 60 * 24))

    @override_settings(SECURE_COOKIES=True)
    def test_login_uses_secure_refresh_cookie_when_production_security_is_enabled(self):
        user = User.objects.create_user(
            username='secure-cookie-user',
            email='secure-cookie@example.com',
            password='safe-password-123',
        )
        UserProfile.objects.create(user=user, role=UserProfile.Role.BUYER)
        client = APIClient(enforce_csrf_checks=True)
        csrf_response = client.get('/api/users/csrf/')
        client.credentials(
            HTTP_X_CSRFTOKEN=csrf_response.cookies['csrftoken'].value,
        )

        response = client.post('/api/token/', {
            'email': 'secure-cookie@example.com',
            'password': 'safe-password-123',
            'remember': True,
        }, format='json')

        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.cookies['refresh_token']['secure'])
        self.assertTrue(response.cookies['remember_refresh']['secure'])

    def test_authenticated_logout_clears_refresh_cookies(self):
        user = User.objects.create_user(
            username='session-user',
            email='session-user@example.com',
            password='safe-password-123',
        )
        UserProfile.objects.create(user=user, role=UserProfile.Role.BUYER)
        refresh = RefreshToken.for_user(user)
        csrf_client = APIClient(enforce_csrf_checks=True)
        csrf_response = csrf_client.get('/api/users/csrf/')
        csrf_client.cookies['refresh_token'] = str(refresh)
        csrf_client.cookies['remember_refresh'] = '1'
        csrf_client.credentials(
            HTTP_AUTHORIZATION=f'Bearer {AccessToken.for_user(user)}',
            HTTP_X_CSRFTOKEN=csrf_response.cookies['csrftoken'].value,
        )

        response = csrf_client.post('/api/users/logout/')

        self.assertEqual(response.status_code, 200)
        self.assertEqual(str(response.cookies['refresh_token']['max-age']), '0')
        self.assertEqual(str(response.cookies['remember_refresh']['max-age']), '0')
