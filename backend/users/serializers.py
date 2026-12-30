
from django.contrib.auth import get_user_model
from django.contrib.auth.password_validation import validate_password
from django.db import transaction
from rest_framework_simplejwt.tokens import RefreshToken
from rest_framework import serializers
from products.models import Product
from config.image_validation import validate_image_upload

from .models import (
    UserProfile,
    WishlistItem,
    CustomRequest,
    CustomMessage,
    CartItem,
)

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

    def validate_username(self, value):
        if User.objects.filter(username__iexact=value).exists():
            raise serializers.ValidationError(
                "This username is already in use."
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


class EmailTokenSerializer(serializers.Serializer):
    email = serializers.EmailField()
    password = serializers.CharField(write_only=True)
    remember = serializers.BooleanField(required=False, default=False)

    def validate(self, attrs):
        email = attrs['email'].strip()
        password = attrs['password']
        user = User.objects.filter(email__iexact=email).first()

        if user is None or not user.check_password(password):
            raise serializers.ValidationError(
                {'detail': 'Invalid email or password.'}
            )

        if not user.is_active:
            raise serializers.ValidationError(
                {'detail': 'This account is inactive.'}
            )

        refresh = RefreshToken.for_user(user)
        attrs['user'] = user
        attrs['refresh'] = str(refresh)
        attrs['access'] = str(refresh.access_token)
        return attrs


class GoogleAuthSerializer(serializers.Serializer):
    credential = serializers.CharField(trim_whitespace=True)
    role = serializers.ChoiceField(
        choices=UserProfile.Role.choices,
        required=False,
        default=UserProfile.Role.BUYER
    )
    remember = serializers.BooleanField(required=False, default=True)


class ProfileSerializer(serializers.ModelSerializer):
    username = serializers.CharField(source='user.username', read_only=True)
    email = serializers.EmailField(source='user.email', read_only=True)
    role = serializers.CharField(read_only=True)
    is_staff = serializers.BooleanField(source='user.is_staff', read_only=True)

    class Meta:
        model = UserProfile
        fields = [
            'id',
            'username',
            'email',
            'role',
            'is_staff',
            'phone',
            'store_name',
            'craft_specialisation',
            'bio',
            'location',
            'profile_photo',
            'cover_image',
            'craft_image',
            'story_heading',
            'techniques',
            'inspiration',
            'is_public',
        ]


class ProfileUpdateSerializer(serializers.ModelSerializer):
    role = serializers.CharField(read_only=True)
    is_public = serializers.BooleanField(read_only=True)

    class Meta:
        model = UserProfile
        fields = [
            'role',
            'phone',
            'store_name',
            'craft_specialisation',
            'bio',
            'location',
            'profile_photo',
            'cover_image',
            'craft_image',
            'story_heading',
            'techniques',
            'inspiration',
            'is_public',
        ]

    def validate_profile_photo(self, value):
        return validate_image_upload(value)

    def validate_cover_image(self, value):
        return validate_image_upload(value)

    def validate_craft_image(self, value):
        return validate_image_upload(value)



class ArtisanSerializer(serializers.ModelSerializer):

    username = serializers.CharField(source='user.username')
    email = serializers.EmailField(source='user.email')

    class Meta:
        model = UserProfile
        fields = [
            'id',
            'username',
            'email',
            'store_name',
            'bio',
            'location',
            'phone',
            'craft_specialisation',
            'profile_photo',
            'cover_image',
            'craft_image',
            'story_heading',
            'techniques',
            'inspiration',
        ]


class ArtisanProductSerializer(serializers.ModelSerializer):

    category_name = serializers.CharField(
        source='category.name',
        read_only=True
    )

    class Meta:
        model = Product
        fields = [
            'id',
            'name',
            'description',
            'price',
            'category',
            'category_name',
            'stock',
            'image',
            'created_at',
        ]



class ArtisanDetailSerializer(ArtisanSerializer):

    products = ArtisanProductSerializer(
        many=True,
        read_only=True
    )

    class Meta(ArtisanSerializer.Meta):
        fields = ArtisanSerializer.Meta.fields + ['products']


class WishlistProductSerializer(serializers.ModelSerializer):
    category_name = serializers.CharField(
        source='category.name',
        read_only=True
    )
    artisan_name = serializers.SerializerMethodField()

    class Meta:
        model = Product
        fields = [
            'id',
            'name',
            'description',
            'price',
            'stock',
            'category',
            'category_name',
            'artisan',
            'artisan_name',
            'image',
            'created_at',
        ]

    def get_artisan_name(self, obj):
        if not obj.artisan:
            return ''
        return obj.artisan.store_name.strip() or obj.artisan.user.username


class WishlistItemSerializer(serializers.ModelSerializer):
    product = WishlistProductSerializer(read_only=True)

    class Meta:
        model = WishlistItem
        fields = ['id', 'product', 'created_at']


class CartItemSerializer(serializers.ModelSerializer):
    product = WishlistProductSerializer(read_only=True)
    subtotal = serializers.SerializerMethodField()

    class Meta:
        model = CartItem
        fields = ['id', 'product', 'quantity', 'subtotal', 'created_at', 'updated_at']
        read_only_fields = ['id', 'product', 'subtotal', 'created_at', 'updated_at']

    def get_subtotal(self, obj):
        return str(obj.product.price * obj.quantity)


class CustomMessageSerializer(serializers.ModelSerializer):
    sender_name = serializers.SerializerMethodField()
    sender_role = serializers.CharField(
        source='sender.role',
        read_only=True
    )

    class Meta:
        model = CustomMessage
        fields = [
            'id',
            'sender',
            'sender_name',
            'sender_role',
            'body',
            'is_read',
            'created_at',
        ]
        read_only_fields = [
            'id',
            'sender',
            'sender_name',
            'sender_role',
            'is_read',
            'created_at',
        ]

    def get_sender_name(self, obj):
        if obj.sender.role == UserProfile.Role.ARTISAN:
            return obj.sender.store_name.strip() or obj.sender.user.username
        return obj.sender.user.username


class CustomRequestSerializer(serializers.ModelSerializer):
    buyer_name = serializers.SerializerMethodField()
    artisan_name = serializers.SerializerMethodField()
    messages = CustomMessageSerializer(many=True, read_only=True)
    unread_count = serializers.SerializerMethodField()

    class Meta:
        model = CustomRequest
        fields = [
            'id',
            'buyer',
            'artisan',
            'buyer_name',
            'artisan_name',
            'title',
            'description',
            'preferred_budget',
            'quantity',
            'occasion',
            'reference_image',
            'status',
            'messages',
            'unread_count',
            'created_at',
            'updated_at',
        ]
        read_only_fields = [
            'id',
            'buyer',
            'buyer_name',
            'artisan_name',
            'messages',
            'unread_count',
            'created_at',
            'updated_at',
        ]

    def get_buyer_name(self, obj):
        return obj.buyer.user.username

    def get_artisan_name(self, obj):
        return obj.artisan.store_name.strip() or obj.artisan.user.username

    def get_unread_count(self, obj):
        request = self.context.get('request')
        if not request or not request.user.is_authenticated:
            return 0
        profile = getattr(request.user, 'profile', None)
        if not profile:
            return 0
        return obj.messages.filter(
            is_read=False
        ).exclude(sender=profile).count()


class CustomRequestCreateSerializer(serializers.ModelSerializer):
    artisan = serializers.PrimaryKeyRelatedField(
        queryset=UserProfile.objects.filter(
            role=UserProfile.Role.ARTISAN,
            is_public=True
        )
    )

    class Meta:
        model = CustomRequest
        fields = [
            'artisan',
            'title',
            'description',
            'preferred_budget',
            'quantity',
            'occasion',
            'reference_image',
        ]

    def validate_title(self, value):
        if not value.strip():
            raise serializers.ValidationError("Request title is required.")
        return value.strip()

    def validate_description(self, value):
        if not value.strip():
            raise serializers.ValidationError("Request description is required.")
        return value.strip()

    def validate_reference_image(self, value):
        return validate_image_upload(value)


class PasswordResetRequestSerializer(serializers.Serializer):
    email = serializers.EmailField()


class PasswordResetConfirmSerializer(serializers.Serializer):
    uid = serializers.CharField()
    token = serializers.CharField()
    password = serializers.CharField(
        write_only=True,
        min_length=8,
        validators=[validate_password],
    )
