from django.contrib.auth import get_user_model
from django.contrib.auth.tokens import default_token_generator
from django.core import mail
from django.test import TestCase, override_settings
from django.utils.http import urlsafe_base64_encode
from rest_framework.test import APIClient

from .models import UserProfile


User = get_user_model()


@override_settings(
    EMAIL_BACKEND='django.core.mail.backends.locmem.EmailBackend',
    DEFAULT_FROM_EMAIL='noreply@example.com',
    PASSWORD_RESET_URL='http://localhost:5173/reset-password',
    PASSWORD_RESET_TIMEOUT=3600,
)
class PasswordResetTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(
            username='reset-user',
            email='reset-user@example.com',
            password='OldPassword123!',
        )
        UserProfile.objects.create(
            user=self.user,
            role=UserProfile.Role.BUYER,
        )
        self.client = APIClient()

    def test_request_sends_reset_email_without_exposing_user_identity(self):
        response = self.client.post(
            '/api/users/password-reset/',
            {'email': 'reset-user@example.com'},
            format='json',
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(mail.outbox), 1)
        self.assertIn('/reset-password/', mail.outbox[0].body)
        self.assertNotIn(self.user.password, mail.outbox[0].body)

    def test_unknown_email_receives_same_generic_success_response(self):
        response = self.client.post(
            '/api/users/password-reset/',
            {'email': 'unknown@example.com'},
            format='json',
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(mail.outbox), 0)

    def test_valid_reset_changes_password_and_token_cannot_be_reused(self):
        uid = urlsafe_base64_encode(str(self.user.pk).encode())
        token = default_token_generator.make_token(self.user)

        response = self.client.post(
            '/api/users/password-reset/confirm/',
            {
                'uid': uid,
                'token': token,
                'password': 'NewPassword123!',
            },
            format='json',
        )

        self.assertEqual(response.status_code, 200)
        self.user.refresh_from_db()
        self.assertTrue(self.user.check_password('NewPassword123!'))

        reused = self.client.post(
            '/api/users/password-reset/confirm/',
            {
                'uid': uid,
                'token': token,
                'password': 'AnotherPassword123!',
            },
            format='json',
        )
        self.assertEqual(reused.status_code, 400)

    def test_invalid_reset_token_is_rejected(self):
        uid = urlsafe_base64_encode(str(self.user.pk).encode())

        response = self.client.post(
            '/api/users/password-reset/confirm/',
            {
                'uid': uid,
                'token': 'invalid-token',
                'password': 'NewPassword123!',
            },
            format='json',
        )

        self.assertEqual(response.status_code, 400)

    @override_settings(PASSWORD_RESET_TIMEOUT=-1)
    def test_expired_reset_token_is_rejected(self):
        uid = urlsafe_base64_encode(str(self.user.pk).encode())
        token = default_token_generator.make_token(self.user)

        response = self.client.post(
            '/api/users/password-reset/confirm/',
            {
                'uid': uid,
                'token': token,
                'password': 'NewPassword123!',
            },
            format='json',
        )

        self.assertEqual(response.status_code, 400)
