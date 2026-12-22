
from django.contrib.auth import get_user_model
from django.contrib.auth.password_validation import validate_password
from django.db import transaction
from rest_framework import serializers

from .models import UserProfile

User = get_user_model()


class RegisterSerializer(serializers.ModelSerializer):

    password = serializers.CharField(
        write_only=True,
        min_length=8,
        validators=[validate_password]
    )

    role = serializers.ChoiceField(
        choices=UserProfile.Role.choices,
        write_only=True
    )

    phone = serializers.CharField(
        max_length=15,
        required=False,
        allow_blank=True,
        write_only=True
    )

    class Meta:
        model = User
        fields = ['username', 'email', 'password', 'role', 'phone']

    def validate_email(self, value):
        if User.objects.filter(email__iexact=value).exists():
            raise serializers.ValidationError(
                "Email already registered."
            )
        return value

    @transaction.atomic
    def create(self, validated_data):

        role = validated_data.pop('role')
        phone = validated_data.pop('phone', '')

        password = validated_data.pop('password')

        user = User.objects.create_user(
            password=password,
            **validated_data
        )

        UserProfile.objects.create(
            user=user,
            role=role,
            phone=phone
        )

        return user
