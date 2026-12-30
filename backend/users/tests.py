from django.contrib.auth import get_user_model
from django.test import TestCase
from rest_framework.test import APIClient

from .models import UserProfile


User = get_user_model()


class StaffProfileTests(TestCase):
    def test_profile_response_exposes_read_only_staff_flag(self):
        user = User.objects.create_user(
            username='staff-buyer',
            email='staff-buyer@example.com',
            password='test-password-123',
            is_staff=True,
        )
        UserProfile.objects.create(user=user, role=UserProfile.Role.BUYER)
        client = APIClient()
        client.force_authenticate(user=user)

        response = client.get('/api/users/profile/')
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.data['is_staff'])

        update_response = client.patch(
            '/api/users/profile/',
            {'is_staff': False},
            format='json',
        )
        self.assertEqual(update_response.status_code, 200)
        self.assertTrue(update_response.data['is_staff'])
        user.refresh_from_db()
        self.assertTrue(user.is_staff)

    def test_staff_user_without_profile_can_login_and_load_admin_identity(self):
        user = User.objects.create_superuser(
            username='staff-without-profile',
            email='staff-without-profile@example.com',
            password='test-password-123',
        )
        client = APIClient()

        login_response = client.post('/api/token/', {
            'email': user.email,
            'password': 'test-password-123',
        }, format='json')
        self.assertEqual(login_response.status_code, 200)
        self.assertIsNone(login_response.data['role'])

        client.force_authenticate(user=user)
        profile_response = client.get('/api/users/profile/')
        self.assertEqual(profile_response.status_code, 200)
        self.assertTrue(profile_response.data['is_staff'])
        self.assertIsNone(profile_response.data['id'])
