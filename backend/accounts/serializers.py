from django.contrib.auth import get_user_model, password_validation
from django.contrib.auth.hashers import check_password
from django.contrib.auth.tokens import default_token_generator
from django.core.exceptions import ValidationError as DjangoValidationError
from django.db import transaction
from django.db.models import F, Q
from django.utils.encoding import force_str
from django.utils import timezone
from django.utils.http import urlsafe_base64_decode
from rest_framework import serializers
from rest_framework.exceptions import AuthenticationFailed
from rest_framework_simplejwt.serializers import TokenObtainPairSerializer

from .models import EmailVerification, UserProfile
from .services import EMAIL_VERIFICATION_MAX_ATTEMPTS

User = get_user_model()


class UserSerializer(serializers.ModelSerializer):
    class Meta:
        model = User
        fields = ("id", "username", "email", "first_name", "last_name")
        read_only_fields = ("id",)

    def validate_email(self, value):
        normalized_email = value.strip().lower()
        users = User.objects.filter(email__iexact=normalized_email)
        if self.instance:
            users = users.exclude(pk=self.instance.pk)
        if users.exists():
            raise serializers.ValidationError("A user with this email already exists.")
        return normalized_email


class UserProfileSerializer(serializers.ModelSerializer):
    class Meta:
        model = UserProfile
        fields = ("monthly_income", "currency")

    def validate_currency(self, value):
        if value != "INR":
            raise serializers.ValidationError("Only INR is currently supported.")
        return value


class EmailOrUsernameTokenObtainPairSerializer(TokenObtainPairSerializer):
    """Allow authentication using either username or email (case-insensitive)."""

    def validate(self, attrs):
        identifier = (attrs.get(self.username_field) or "").strip()
        password = attrs.get("password") or ""
        matched = (
            User.objects.filter(
                Q(username__iexact=identifier) | Q(email__iexact=identifier)
            )
            .order_by("-is_active", "id")
            .first()
        )
        if matched is not None:
            if not matched.is_active and matched.check_password(password):
                raise AuthenticationFailed(
                    "Please verify your email address before signing in."
                )
            attrs[self.username_field] = matched.get_username()
        return super().validate(attrs)


class RegisterSerializer(serializers.ModelSerializer):
    password = serializers.CharField(write_only=True, trim_whitespace=False)

    class Meta:
        model = User
        fields = ("id", "username", "email", "password", "first_name", "last_name")
        read_only_fields = ("id",)
        extra_kwargs = {
            "email": {"required": True},
            "username": {"required": True, "validators": []},
        }

    def validate_username(self, value):
        cleaned = value.strip()
        if not cleaned:
            raise serializers.ValidationError("Username cannot be empty.")
        return cleaned

    def validate_email(self, value):
        normalized_email = value.strip().lower()
        if User.objects.filter(email__iexact=normalized_email, is_active=True).exists():
            raise serializers.ValidationError("A user with this email already exists.")
        return normalized_email

    def validate(self, attrs):
        username = attrs.get("username", "")
        email = attrs.get("email", "")

        pending_by_email = User.objects.filter(
            email__iexact=email, is_active=False
        ).first()

        username_qs = User.objects.filter(username__iexact=username)
        if pending_by_email is not None:
            username_qs = username_qs.exclude(pk=pending_by_email.pk)
        # Allow overwriting an abandoned unverified account if its username matches,
        # but reject if any active user (or a different unverified email) owns it.
        if username_qs.exists():
            raise serializers.ValidationError(
                {"username": ["A user with that username already exists."]}
            )

        candidate = User(
            username=username,
            email=email,
            first_name=attrs.get("first_name", ""),
            last_name=attrs.get("last_name", ""),
        )
        try:
            password_validation.validate_password(attrs["password"], candidate)
        except DjangoValidationError as exc:
            raise serializers.ValidationError(
                {"password": list(exc.messages)}
            ) from exc

        attrs["_pending_user"] = pending_by_email
        return attrs

    @transaction.atomic
    def create(self, validated_data):
        pending_user = validated_data.pop("_pending_user", None)
        password = validated_data.pop("password")
        if pending_user is not None:
            pending_user.username = validated_data["username"]
            pending_user.email = validated_data["email"]
            pending_user.first_name = validated_data.get("first_name", "")
            pending_user.last_name = validated_data.get("last_name", "")
            pending_user.set_password(password)
            pending_user.save()
            UserProfile.objects.get_or_create(user=pending_user)
            return pending_user

        user = User(is_active=False, **validated_data)
        user.set_password(password)
        user.save()
        UserProfile.objects.create(user=user)
        return user


class LogoutSerializer(serializers.Serializer):
    refresh = serializers.CharField()

    def validate(self, attrs):
        from rest_framework_simplejwt.exceptions import TokenError
        from rest_framework_simplejwt.tokens import RefreshToken

        try:
            attrs["token"] = RefreshToken(attrs["refresh"])
        except TokenError as exc:
            raise serializers.ValidationError(
                {"refresh": "Refresh token is invalid or expired."}
            ) from exc
        return attrs


class PasswordResetRequestSerializer(serializers.Serializer):
    email = serializers.EmailField()

    def validate_email(self, value):
        return value.strip().lower()


class EmailVerificationRequestSerializer(serializers.Serializer):
    email = serializers.EmailField()

    def validate_email(self, value):
        return value.strip().lower()


class EmailVerificationSerializer(serializers.Serializer):
    email = serializers.EmailField()
    code = serializers.RegexField(r"^\d{6}$", min_length=6, max_length=6)

    def validate_email(self, value):
        return value.strip().lower()

    def validate(self, attrs):
        user = User.objects.filter(
            email__iexact=attrs["email"],
            is_active=False,
        ).first()
        verification = (
            EmailVerification.objects.filter(user=user).first()
            if user is not None
            else None
        )
        if (
            verification is None
            or verification.expires_at <= timezone.now()
            or verification.attempts >= EMAIL_VERIFICATION_MAX_ATTEMPTS
        ):
            raise serializers.ValidationError(
                {"detail": "The verification code is invalid or expired. Request a new code."}
            )

        if not check_password(attrs["code"], verification.code_hash):
            EmailVerification.objects.filter(pk=verification.pk).update(
                attempts=F("attempts") + 1
            )
            raise serializers.ValidationError(
                {"detail": "The verification code is invalid or expired. Request a new code."}
            )

        attrs["user"] = user
        return attrs


class PasswordResetConfirmSerializer(serializers.Serializer):
    uid = serializers.CharField()
    token = serializers.CharField()
    new_password = serializers.CharField(write_only=True, trim_whitespace=False)

    def validate(self, attrs):
        try:
            user_id = force_str(urlsafe_base64_decode(attrs["uid"]))
            user = User.objects.get(pk=user_id, is_active=True)
        except (TypeError, ValueError, OverflowError, User.DoesNotExist) as exc:
            raise serializers.ValidationError(
                {"detail": "This password reset link is invalid or has expired."}
            ) from exc

        if not default_token_generator.check_token(user, attrs["token"]):
            raise serializers.ValidationError(
                {"detail": "This password reset link is invalid or has expired."}
            )

        try:
            password_validation.validate_password(attrs["new_password"], user)
        except DjangoValidationError as exc:
            raise serializers.ValidationError(
                {"new_password": list(exc.messages)}
            ) from exc

        attrs["user"] = user
        return attrs
