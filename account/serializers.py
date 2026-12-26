import re
from django.contrib.auth import authenticate, get_user_model
from django.contrib.auth.password_validation import validate_password
from rest_framework import serializers

User = get_user_model()
def _normalize_dob(value: str) -> str:
    digits = re.sub(r"\D", "", value.strip())
    if (
        len(digits) == 8
        and digits[:4].isdigit()
        and int(digits[:4]) >= 1900
        and 1 <= int(digits[4:6]) <= 12
    ):
        return f"{digits[6:8]}{digits[4:6]}{digits[:4]}"
    return digits or value.strip()


def validate_strong_password(value: str, user=None) -> str:
    if len(value) < 8:
        raise serializers.ValidationError("Password must be at least 8 characters long.")
    if not re.search(r"[A-Z]", value):
        raise serializers.ValidationError("Password must contain at least one uppercase letter.")
    if not re.search(r"\d", value):
        raise serializers.ValidationError("Password must contain at least one number.")
    if not re.search(r"[^A-Za-z0-9]", value):
        raise serializers.ValidationError("Password must contain at least one special character.")
    validate_password(value, user=user)
    return value


class LoginSerializer(serializers.Serializer):
    customer_id = serializers.CharField(max_length=32)
    password = serializers.CharField(write_only=True)

    def validate(self, attrs):
        request = self.context.get("request")
        customer_id = attrs["customer_id"].strip().upper()
        raw_password = attrs["password"]

        user = authenticate(request=request, username=customer_id, password=raw_password)
        if user is None:
            dob_password = _normalize_dob(raw_password)
            if dob_password != raw_password:
                user = authenticate(request=request, username=customer_id, password=dob_password)

        if user is None or not user.is_active:
            raise serializers.ValidationError("Invalid Customer ID or password.")

        attrs["user"] = user
        return attrs


class ChangePasswordOTPConfirmSerializer(serializers.Serializer):
    current_password = serializers.CharField(write_only=True)
    otp = serializers.CharField(min_length=6, max_length=6)
    new_password = serializers.CharField(write_only=True)
    confirm_password = serializers.CharField(write_only=True)

    def validate_current_password(self, value):
        request = self.context.get("request")
        user = getattr(request, "user", None)
        if not user or not user.check_password(value):
            raise serializers.ValidationError("Current password is incorrect.")
        return value

    def validate(self, attrs):
        request = self.context.get("request")
        user = getattr(request, "user", None)

        if attrs["new_password"] != attrs["confirm_password"]:
            raise serializers.ValidationError("Passwords do not match.")
        if attrs["current_password"] == attrs["new_password"]:
            raise serializers.ValidationError("New password must be different from the current password.")

        validate_strong_password(attrs["new_password"], user=user)
        attrs["otp"] = attrs["otp"].strip()
        return attrs


class ForgotPasswordRequestSerializer(serializers.Serializer):
    customer_id = serializers.CharField(max_length=32)
    email = serializers.EmailField(max_length=254)

    def validate(self, attrs):
        customer_id = attrs["customer_id"].strip().upper()
        email = attrs["email"].strip().lower()

        try:
            user = User.objects.get(customer_id=customer_id, is_active=True)
        except User.DoesNotExist:
            raise serializers.ValidationError("No active customer matches those details.")

        if not user.is_email_verified or (user.email or "").strip().lower() != email:
            raise serializers.ValidationError("Verified email does not match this Customer ID.")

        attrs["user"] = user
        return attrs


class ForgotPasswordConfirmSerializer(serializers.Serializer):
    customer_id = serializers.CharField(max_length=32)
    otp = serializers.CharField(min_length=6, max_length=6)
    new_password = serializers.CharField(write_only=True)
    confirm_password = serializers.CharField(write_only=True)

    def validate(self, attrs):
        customer_id = attrs["customer_id"].strip().upper()
        try:
            user = User.objects.get(customer_id=customer_id, is_active=True)
        except User.DoesNotExist:
            raise serializers.ValidationError("Invalid Customer ID or OTP.")

        if attrs["new_password"] != attrs["confirm_password"]:
            raise serializers.ValidationError("Passwords do not match.")

        validate_strong_password(attrs["new_password"], user=user)
        attrs["user"] = user
        attrs["otp"] = attrs["otp"].strip()
        return attrs