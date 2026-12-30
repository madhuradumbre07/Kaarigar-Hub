from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.test import TestCase, override_settings
from rest_framework.test import APIClient

from users.models import UserProfile

User = get_user_model()


@override_settings(GOOGLE_CLIENT_ID='test-google-client-id')
class GoogleAuthTests(TestCase):
    def setUp(self):
        self.client = APIClient(enforce_csrf_checks=True)
        self.client.get('/api/users/csrf/')
        self.client.credentials(
            HTTP_X_CSRFTOKEN=self.client.cookies['csrftoken'].value
        )

    @staticmethod
    def verified_claims(email, subject):
        return {
            'email': email,
            'email_verified': True,
            'sub': subject,
            'iss': 'https://accounts.google.com',
        }

    @patch('users.views.id_token.verify_oauth2_token')
    def test_creates_buyer_and_issues_refresh_cookie(self, verify_token):
        verify_token.return_value = self.verified_claims(
            'buyer@example.com',
            'google-buyer-sub',
        )

        response = self.client.post(
            '/api/token/google/',
            {
                'credential': 'valid-token',
                'role': UserProfile.Role.BUYER,
            },
            format='json',
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data['role'], UserProfile.Role.BUYER)
        self.assertTrue(response.data['is_new'])
        self.assertTrue(response.cookies['refresh_token']['httponly'])
        self.assertTrue(
            UserProfile.objects.filter(
                google_sub='google-buyer-sub',
                role=UserProfile.Role.BUYER,
            ).exists()
        )
        verify_token.assert_called_once()
        self.assertEqual(verify_token.call_args.kwargs['audience'], 'test-google-client-id')

    @patch('users.views.id_token.verify_oauth2_token')
    def test_creates_artisan_with_requested_registration_role(self, verify_token):
        verify_token.return_value = self.verified_claims(
            'artisan@example.com',
            'google-artisan-sub',
        )

        response = self.client.post(
            '/api/token/google/',
            {
                'credential': 'valid-token',
                'role': UserProfile.Role.ARTISAN,
            },
            format='json',
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data['role'], UserProfile.Role.ARTISAN)
        self.assertEqual(
            UserProfile.objects.get(google_sub='google-artisan-sub').role,
            UserProfile.Role.ARTISAN,
        )

    @patch('users.views.id_token.verify_oauth2_token')
    def test_existing_google_identity_keeps_its_role(self, verify_token):
        user = User.objects.create_user(
            username='existing-artisan',
            email='artisan@example.com',
        )
        UserProfile.objects.create(
            user=user,
            role=UserProfile.Role.ARTISAN,
            google_sub='google-artisan-sub',
        )
        verify_token.return_value = self.verified_claims(
            'changed-email@example.com',
            'google-artisan-sub',
        )

        response = self.client.post(
            '/api/token/google/',
            {
                'credential': 'valid-token',
                'role': UserProfile.Role.BUYER,
            },
            format='json',
        )

        self.assertEqual(response.status_code, 200)
        self.assertFalse(response.data['is_new'])
        self.assertEqual(response.data['role'], UserProfile.Role.ARTISAN)
        self.assertEqual(UserProfile.objects.get(user=user).role, UserProfile.Role.ARTISAN)

    @patch('users.views.id_token.verify_oauth2_token')
    def test_rejects_invalid_token(self, verify_token):
        verify_token.side_effect = ValueError('invalid token')

        response = self.client.post(
            '/api/token/google/',
            {'credential': 'invalid-token'},
            format='json',
        )

        self.assertEqual(response.status_code, 401)

    @patch('users.views.id_token.verify_oauth2_token')
    def test_rejects_unverified_email(self, verify_token):
        claims = self.verified_claims('unverified@example.com', 'unverified-sub')
        claims['email_verified'] = False
        verify_token.return_value = claims

        response = self.client.post(
            '/api/token/google/',
            {'credential': 'valid-token'},
            format='json',
        )

        self.assertEqual(response.status_code, 401)
        self.assertFalse(User.objects.filter(email='unverified@example.com').exists())

    @patch('users.views.id_token.verify_oauth2_token')
    def test_does_not_link_existing_password_account_by_email(self, verify_token):
        user = User.objects.create_user(
            username='password-user',
            email='same@example.com',
            password='safe-password-123',
        )
        UserProfile.objects.create(user=user, role=UserProfile.Role.BUYER)
        verify_token.return_value = self.verified_claims(
            'same@example.com',
            'different-google-sub',
        )

        response = self.client.post(
            '/api/token/google/',
            {'credential': 'valid-token'},
            format='json',
        )

        self.assertEqual(response.status_code, 409)
        self.assertEqual(User.objects.filter(email__iexact='same@example.com').count(), 1)
        self.assertIsNone(UserProfile.objects.get(user=user).google_sub)

    @patch('users.views.id_token.verify_oauth2_token')
    def test_existing_password_login_still_works(self, verify_token):
        user = User.objects.create_user(
            username='password-user',
            email='same@example.com',
            password='safe-password-123',
        )
        UserProfile.objects.create(user=user, role=UserProfile.Role.BUYER)

        response = self.client.post(
            '/api/token/',
            {
                'email': 'same@example.com',
                'password': 'safe-password-123',
            },
            format='json',
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data['role'], UserProfile.Role.BUYER)
        self.assertTrue(response.cookies['refresh_token']['httponly'])

    @patch('users.views.id_token.verify_oauth2_token')
    def test_google_role_permissions_remain_enforced(self, verify_token):
        verify_token.return_value = self.verified_claims(
            'artisan@example.com',
            'google-artisan-sub',
        )
        response = self.client.post(
            '/api/token/google/',
            {
                'credential': 'valid-token',
                'role': UserProfile.Role.ARTISAN,
            },
            format='json',
        )

        self.client.credentials(
            HTTP_AUTHORIZATION=f"Bearer {response.data['access']}"
        )
        cart_response = self.client.get('/api/users/cart/')

        self.assertEqual(response.status_code, 200)
        self.assertEqual(cart_response.status_code, 403)
