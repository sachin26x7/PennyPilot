import hashlib
import logging

from django.core.cache import cache
from django.db import IntegrityError, OperationalError, connection, transaction
from django.db.migrations.executor import MigrationExecutor
from rest_framework import generics, permissions, status
from rest_framework.exceptions import AuthenticationFailed
from rest_framework.response import Response
from rest_framework.throttling import AnonRateThrottle
from rest_framework.views import APIView
from rest_framework_simplejwt.exceptions import TokenError
from rest_framework_simplejwt.tokens import RefreshToken
from rest_framework_simplejwt.views import TokenObtainPairView, TokenRefreshView

from .models import UserProfile
from .serializers import (
    EmailOrUsernameTokenObtainPairSerializer,
    LogoutSerializer,
    RegisterSerializer,
    UserProfileSerializer,
    UserSerializer,
)


logger = logging.getLogger(__name__)


class RegisterView(generics.CreateAPIView):
    serializer_class = RegisterSerializer
    permission_classes = [permissions.AllowAny]
    throttle_classes = [AnonRateThrottle]

    def create(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)
        try:
            serializer.is_valid(raise_exception=True)
            user = serializer.save()
        except OperationalError:
            logger.exception(
                "Registration failed because the database is unavailable or not migrated."
            )
            return Response(
                {
                    "detail": (
                        "Registration is temporarily unavailable. Please try again later."
                    )
                },
                status=status.HTTP_503_SERVICE_UNAVAILABLE,
            )
        except IntegrityError:
            logger.exception("Registration failed due to a database integrity constraint.")
            return Response(
                {"detail": "Account data conflicts with a database constraint."},
                status=status.HTTP_409_CONFLICT,
            )

        refresh = RefreshToken.for_user(user)
        return Response(
            {
                "user": UserSerializer(user).data,
                "profile": UserProfileSerializer(user.profile).data,
                "refresh": str(refresh),
                "access": str(refresh.access_token),
            },
            status=status.HTTP_201_CREATED,
        )


class HealthCheckView(APIView):
    """Readiness check verifying DB connection, pending migrations, and accounts_user table."""

    permission_classes = [permissions.AllowAny]
    authentication_classes = []
    throttle_classes = []

    def get(self, request):
        try:
            with connection.cursor() as cursor:
                cursor.execute("SELECT 1")
            tables = set(connection.introspection.table_names())
            executor = MigrationExecutor(connection)
            targets = executor.loader.graph.leaf_nodes()
            pending_count = len(executor.migration_plan(targets))
        except OperationalError:
            logger.exception("Database health check failed.")
            return Response(
                {
                    "status": "unavailable",
                    "database": "error",
                    "accounts_user_table": False,
                    "migrations_applied": False,
                },
                status=status.HTTP_503_SERVICE_UNAVAILABLE,
            )

        has_user_table = "accounts_user" in tables
        migrations_applied = pending_count == 0
        if not has_user_table or not migrations_applied:
            logger.error(
                "Database health check failed (accounts_user=%s, pending_migrations=%d).",
                has_user_table,
                pending_count,
            )
            return Response(
                {
                    "status": "unavailable",
                    "database": "unmigrated",
                    "accounts_user_table": has_user_table,
                    "migrations_applied": migrations_applied,
                },
                status=status.HTTP_503_SERVICE_UNAVAILABLE,
            )

        return Response(
            {
                "status": "ok",
                "database": "connected",
                "accounts_user_table": True,
                "migrations_applied": True,
            },
            status=status.HTTP_200_OK,
        )


class LoginRateThrottle(AnonRateThrottle):
    scope = "login"


class TokenRefreshRateThrottle(AnonRateThrottle):
    scope = "token_refresh"


LOGIN_MAX_FAILURES = 5
LOGIN_LOCKOUT_SECONDS = 300


def _login_cache_key(prefix, identifier):
    digest = hashlib.sha256(identifier.encode("utf-8")).hexdigest()[:32]
    return f"{prefix}:{digest}"


class LoginView(TokenObtainPairView):
    serializer_class = EmailOrUsernameTokenObtainPairSerializer
    permission_classes = [permissions.AllowAny]
    throttle_classes = [LoginRateThrottle]

    def post(self, request, *args, **kwargs):
        raw_ident = request.data.get("username") if isinstance(request.data, dict) else ""
        ident = str(raw_ident or "").strip().lower()
        lock_key = _login_cache_key("login-lock", ident) if ident else None
        fail_key = _login_cache_key("login-fail", ident) if ident else None

        if lock_key and cache.get(lock_key):
            return Response(
                {
                    "detail": (
                        "Too many failed sign-in attempts. Please wait 5 minutes and try again."
                    )
                },
                status=status.HTTP_429_TOO_MANY_REQUESTS,
            )

        try:
            response = super().post(request, *args, **kwargs)
        except AuthenticationFailed:
            if fail_key:
                attempts = cache.get(fail_key, 0) + 1
                cache.set(fail_key, attempts, timeout=LOGIN_LOCKOUT_SECONDS)
                if attempts >= LOGIN_MAX_FAILURES:
                    cache.set(lock_key, True, timeout=LOGIN_LOCKOUT_SECONDS)
            raise
        except OperationalError:
            logger.exception(
                "Login failed because the database is unavailable or not migrated."
            )
            return Response(
                {
                    "detail": (
                        "Sign-in is temporarily unavailable. Please try again later."
                    )
                },
                status=status.HTTP_503_SERVICE_UNAVAILABLE,
            )

        if fail_key:
            cache.delete(fail_key)
        if lock_key:
            cache.delete(lock_key)
        return response


class ThrottledTokenRefreshView(TokenRefreshView):
    throttle_classes = [TokenRefreshRateThrottle]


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
