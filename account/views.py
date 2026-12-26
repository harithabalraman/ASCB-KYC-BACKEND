from django.db import transaction
from django.utils import timezone
from rest_framework import status
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView
from rest_framework_simplejwt.authentication import JWTAuthentication
from rest_framework_simplejwt.tokens import AccessToken

from .email import EmailDeliveryError, send_otp_email
from .models import PasswordResetOTP
from .serializers import (
    ChangePasswordOTPConfirmSerializer,
    ForgotPasswordConfirmSerializer,
    ForgotPasswordRequestSerializer,
    LoginSerializer,
)


class LoginView(APIView):
    authentication_classes = []
    permission_classes = [AllowAny]

    def post(self, request):
        serializer = LoginSerializer(data=request.data, context={"request": request})
        serializer.is_valid(raise_exception=True)
        user = serializer.validated_data["user"]

        access = AccessToken.for_user(user)
        return Response(
            {
                "access": str(access),
                "customer_id": user.customer_id,
                "must_change_password": user.must_change_password,
                "is_email_verified": user.is_email_verified,
            },
            status=status.HTTP_200_OK,
        )


def _mask_email(email: str) -> str:
    local, _, domain = (email or "").partition("@")
    if not domain:
        return "***"
    prefix = local[:2] if len(local) >= 2 else local[:1]
    return f"{prefix}{'*' * max(1, len(local) - len(prefix))}@{domain}"


class SendChangePasswordOTPView(APIView):
    authentication_classes = [JWTAuthentication]
    permission_classes = [IsAuthenticated]

    def post(self, request):
        user = request.user
        if not user.email or not user.is_email_verified:
            return Response(
                {"detail": "No verified email address registered."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        otp_record, raw_code = PasswordResetOTP.issue_for_user(
            user,
            purpose=PasswordResetOTP.Purpose.CHANGE_PASSWORD,
            ttl_minutes=10,
        )

        try:
            send_otp_email(
                user.email,
                raw_code,
                purpose=PasswordResetOTP.Purpose.CHANGE_PASSWORD,
                ttl_minutes=10,
            )
        except EmailDeliveryError as exc:
            otp_record.is_used = True
            otp_record.save(update_fields=["is_used"])
            return Response(
                {"detail": str(exc)},
                status=status.HTTP_503_SERVICE_UNAVAILABLE,
            )

        return Response(
            {
                "detail": "OTP sent to registered email address.",
                "email_masked": _mask_email(user.email),
            },
            status=status.HTTP_200_OK,
        )


class ChangePasswordView(APIView):
    authentication_classes = [JWTAuthentication]
    permission_classes = [IsAuthenticated]

    def post(self, request):
        serializer = ChangePasswordOTPConfirmSerializer(
            data=request.data,
            context={"request": request},
        )
        serializer.is_valid(raise_exception=True)

        user = request.user
        otp_record = (
            PasswordResetOTP.objects.filter(
                user=user,
                purpose=PasswordResetOTP.Purpose.CHANGE_PASSWORD,
                is_used=False,
            )
            .order_by("-created_at")
            .first()
        )
        if not otp_record or not otp_record.verify_code(serializer.validated_data["otp"]):
            return Response(
                {"detail": "Invalid or expired OTP."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        with transaction.atomic():
            user.set_password(serializer.validated_data["new_password"])
            user.must_change_password = False
            user.password_changed_at = timezone.now()
            user.save(update_fields=["password", "must_change_password", "password_changed_at"])

        return Response(
            {
                "detail": "Password updated successfully.",
                "must_change_password": user.must_change_password,
            },
            status=status.HTTP_200_OK,
        )


class ForgotPasswordRequestView(APIView):
    """Step 1: Verify customer_id + email and send a 6-digit OTP via email."""

    authentication_classes = []
    permission_classes = [AllowAny]

    def post(self, request):
        serializer = ForgotPasswordRequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        user = serializer.validated_data["user"]

        otp_record, raw_code = PasswordResetOTP.issue_for_user(
            user,
            purpose=PasswordResetOTP.Purpose.RESET_PASSWORD,
            ttl_minutes=10,
        )

        try:
            send_otp_email(
                user.email,
                raw_code,
                purpose=PasswordResetOTP.Purpose.RESET_PASSWORD,
                ttl_minutes=10,
            )
        except EmailDeliveryError as exc:
            otp_record.is_used = True
            otp_record.save(update_fields=["is_used"])
            return Response(
                {"detail": str(exc)},
                status=status.HTTP_503_SERVICE_UNAVAILABLE,
            )

        return Response(
            {
                "detail": "OTP sent to your registered email address.",
                "email_masked": _mask_email(user.email),
            },
            status=status.HTTP_200_OK,
        )


class ForgotPasswordConfirmView(APIView):
    """Step 2: Verify the OTP and update the customer's password."""

    authentication_classes = []
    permission_classes = [AllowAny]

    def post(self, request):
        serializer = ForgotPasswordConfirmSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        user = serializer.validated_data["user"]

        otp_record = (
            PasswordResetOTP.objects.filter(
                user=user,
                purpose=PasswordResetOTP.Purpose.RESET_PASSWORD,
                is_used=False,
            )
            .order_by("-created_at")
            .first()
        )
        if not otp_record or not otp_record.verify_code(serializer.validated_data["otp"]):
            return Response(
                {"detail": "Invalid or expired OTP."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        with transaction.atomic():
            user.set_password(serializer.validated_data["new_password"])
            user.must_change_password = False
            user.password_changed_at = timezone.now()
            user.save(update_fields=["password", "must_change_password", "password_changed_at"])

        return Response(
            {"detail": "Password reset successful. You can now log in with your new password."},
            status=status.HTTP_200_OK,
        )


class LogoutView(APIView):
    authentication_classes = [JWTAuthentication]
    permission_classes = [IsAuthenticated]

    def post(self, request):
        response = Response(
            {"detail": "Logged out successfully."},
            status=status.HTTP_200_OK,
        )
        response.delete_cookie("access")
        response.delete_cookie("refresh")
        return response