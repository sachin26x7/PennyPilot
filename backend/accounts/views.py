from django.conf import settings
from django.contrib.auth import get_user_model
from django.contrib.auth.tokens import default_token_generator
from django.db import transaction
from django.utils.encoding import force_bytes
from django.utils import timezone
from django.utils.http import urlsafe_base64_encode
from rest_framework import generics, permissions, status
from rest_framework.response import Response
from rest_framework.throttling import AnonRateThrottle
from rest_framework.views import APIView
from rest_framework_simplejwt.exceptions import TokenError
from rest_framework_simplejwt.token_blacklist.models import (
    BlacklistedToken,
    OutstandingToken,
)
from rest_framework_simplejwt.tokens import RefreshToken
from rest_framework_simplejwt.views import TokenObtainPairView

from .models import EmailVerification, UserProfile
from .serializers import (
    EmailOrUsernameTokenObtainPairSerializer,
    EmailVerificationRequestSerializer,
    EmailVerificationSerializer,
    LogoutSerializer,
    PasswordResetConfirmSerializer,
    PasswordResetRequestSerializer,
    RegisterSerializer,
    UserProfileSerializer,
    UserSerializer,
)
from .services import (
    EMAIL_VERIFICATION_RESEND_COOLDOWN,
    EmailDeliveryError,
    issue_email_verification_code,
    send_transactional_email,
)

User = get_user_model()


class EmailVerificationResendThrottle(AnonRateThrottle):
    scope = "email_verification_resend"


class RegisterView(generics.CreateAPIView):
    serializer_class = RegisterSerializer
    permission_classes = [permissions.AllowAny]
    throttle_classes = [AnonRateThrottle]

    def create(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        user = serializer.save()
        try:
            issue_email_verification_code(user)
        except EmailDeliveryError:
            return Response(
                {
                    "detail": (
                        "Your account was created, but the verification email "
                        "could not be sent. Check SMTP settings and resend the code."
                    ),
                    "email": user.email,
                },
                status=status.HTTP_503_SERVICE_UNAVAILABLE,
            )
        return Response(
            {
                "detail": "A verification code has been sent to your email.",
                "email": user.email,
            },
            status=status.HTTP_201_CREATED,
        )


class EmailVerificationView(APIView):
    permission_classes = [permissions.AllowAny]
    throttle_classes = [AnonRateThrottle]

    def post(self, request):
        serializer = EmailVerificationSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        user = serializer.validated_data["user"]
        user.is_active = True
        user.save(update_fields=["is_active"])
        EmailVerification.objects.filter(user=user).delete()

        refresh = RefreshToken.for_user(user)
        return Response(
            {
                "user": UserSerializer(user).data,
                "refresh": str(refresh),
                "access": str(refresh.access_token),
            },
            status=status.HTTP_200_OK,
        )


class ResendEmailVerificationView(APIView):
    permission_classes = [permissions.AllowAny]
    throttle_classes = [EmailVerificationResendThrottle]

    def post(self, request):
        serializer = EmailVerificationRequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        user = User.objects.filter(
            email__iexact=serializer.validated_data["email"],
            is_active=False,
        ).first()

        if user:
            verification = EmailVerification.objects.filter(user=user).first()
            now = timezone.now()
            if (
                verification is None
                or verification.sent_at is None
                or now >= verification.sent_at + EMAIL_VERIFICATION_RESEND_COOLDOWN
            ):
                try:
                    issue_email_verification_code(user)
                except EmailDeliveryError:
                    return Response(
                        {
                            "detail": (
                                "The verification email could not be sent. "
                                "Check SMTP settings and try again."
                            )
                        },
                        status=status.HTTP_503_SERVICE_UNAVAILABLE,
                    )

        return Response(
            {
                "detail": (
                    "If an unverified account exists and can receive a new code, "
                    "verification instructions will be sent."
                )
            },
            status=status.HTTP_200_OK,
        )


class LoginView(TokenObtainPairView):
    serializer_class = EmailOrUsernameTokenObtainPairSerializer
    permission_classes = [permissions.AllowAny]
    throttle_classes = [AnonRateThrottle]


class LogoutView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    def post(self, request):
        serializer = LogoutSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        token = serializer.validated_data["token"]
        if str(token["user_id"]) != str(request.user.pk):
            return Response(
                {"detail": "Refresh token does not belong to the authenticated user."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        try:
            token.blacklist()
        except TokenError:
            return Response(
                {"detail": "Refresh token is invalid or expired."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        return Response(status=status.HTTP_204_NO_CONTENT)


class MeView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    def get(self, request):
        profile, _ = UserProfile.objects.get_or_create(user=request.user)
        return Response(
            {
                "user": UserSerializer(request.user).data,
                "profile": UserProfileSerializer(profile).data,
            }
        )

    @transaction.atomic
    def patch(self, request):
        profile, _ = UserProfile.objects.get_or_create(user=request.user)
        user_serializer = UserSerializer(
            request.user,
            data=request.data,
            partial=True,
        )
        profile_serializer = UserProfileSerializer(
            profile,
            data=request.data,
            partial=True,
        )
        user_serializer.is_valid(raise_exception=True)
        profile_serializer.is_valid(raise_exception=True)
        user_serializer.save()
        profile_serializer.save()
        return Response(
            {
                "user": user_serializer.data,
                "profile": profile_serializer.data,
            }
        )


class PasswordResetRequestView(APIView):
    permission_classes = [permissions.AllowAny]
    throttle_classes = [AnonRateThrottle]

    def post(self, request):
        serializer = PasswordResetRequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        email = serializer.validated_data["email"]
        user = User.objects.filter(email__iexact=email, is_active=True).first()

        if user:
            uid = urlsafe_base64_encode(force_bytes(user.pk))
            token = default_token_generator.make_token(user)
            frontend_base = settings.FRONTEND_URL.rstrip("/")
            reset_url = f"{frontend_base}/reset-password/{uid}/{token}"
            try:
                send_transactional_email(
                    subject="Reset your PennyPilot password",
                    message=(
                        "You requested a password reset for your PennyPilot workspace.\n\n"
                        f"Open this link to set a new password:\n{reset_url}\n\n"
                        "If you did not request this, you can safely ignore this message."
                    ),
                    recipient=user.email,
                )
            except EmailDeliveryError:
                return Response(
                    {
                        "detail": (
                            "The email service could not send password reset "
                            "instructions. Check SMTP settings and try again."
                        )
                    },
                    status=status.HTTP_503_SERVICE_UNAVAILABLE,
                )

        return Response(
            {
                "detail": (
                    "If an account with that email exists, password reset "
                    "instructions have been sent."
                )
            },
            status=status.HTTP_200_OK,
        )


class PasswordResetConfirmView(APIView):
    permission_classes = [permissions.AllowAny]
    throttle_classes = [AnonRateThrottle]

    @transaction.atomic
    def post(self, request):
        serializer = PasswordResetConfirmSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        user = serializer.validated_data["user"]
        user.set_password(serializer.validated_data["new_password"])
        user.save(update_fields=["password"])

        for outstanding in OutstandingToken.objects.filter(user=user):
            BlacklistedToken.objects.get_or_create(token=outstanding)

        return Response(
            {
                "detail": (
                    "Your password has been reset. You can now sign in with "
                    "your new password."
                )
            },
            status=status.HTTP_200_OK,
        )
