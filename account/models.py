from datetime import date, timedelta
import hashlib
import secrets

from django.conf import settings
from django.contrib.auth.models import AbstractBaseUser, BaseUserManager, PermissionsMixin
from django.db import models
from django.utils import timezone


class CustomerManager(BaseUserManager):
    def create_user(self, customer_id, date_of_birth, password=None, **extra_fields):
        if not customer_id:
            raise ValueError("Customer ID is required")
        if not date_of_birth:
            raise ValueError("Date of birth is required")

        if isinstance(date_of_birth, str):
            date_of_birth = date.fromisoformat(date_of_birth)

        if "email" in extra_fields and extra_fields["email"]:
            extra_fields["email"] = self.normalize_email(extra_fields["email"]).strip().lower()

        customer_id = customer_id.strip().upper()
        raw_password = password or date_of_birth.strftime("%d%m%Y")

        user = self.model(
            customer_id=customer_id,
            date_of_birth=date_of_birth,
            **extra_fields,
        )
        user.set_password(raw_password)
        user.save(using=self._db)
        return user

    def create_superuser(self, customer_id, password=None, date_of_birth=None, **extra_fields):
        extra_fields.setdefault("is_staff", True)
        extra_fields.setdefault("is_superuser", True)
        extra_fields.setdefault("must_change_password", False)

        dob = date_of_birth or extra_fields.pop("date_of_birth", None) or date(2000, 1, 1)
        return self.create_user(customer_id, dob, password=password, **extra_fields)


class CustomerUser(AbstractBaseUser, PermissionsMixin):
    customer_id = models.CharField(max_length=32, unique=True)
    date_of_birth = models.DateField()
    email = models.EmailField(unique=True, null=True, blank=True)
    is_email_verified = models.BooleanField(default=False)
    must_change_password = models.BooleanField(default=True)
    password_changed_at = models.DateTimeField(null=True, blank=True)
    is_active = models.BooleanField(default=True)
    is_staff = models.BooleanField(default=False)

    objects = CustomerManager()

    USERNAME_FIELD = "customer_id"
    REQUIRED_FIELDS = ["date_of_birth"]

    def __str__(self):
        return self.customer_id


def hash_otp_code(code: str) -> str:
    return hashlib.sha256(code.strip().encode("utf-8")).hexdigest()


class PasswordResetOTP(models.Model):
    class Purpose(models.TextChoices):
        CHANGE_PASSWORD = "change_password", "Change Password"
        RESET_PASSWORD = "reset_password", "Reset Password"

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="password_reset_otps",
    )
    purpose = models.CharField(max_length=20, choices=Purpose.choices)
    email = models.EmailField(max_length=254)
    code_hash = models.CharField(max_length=64, db_index=True)
    expires_at = models.DateTimeField()
    attempts = models.PositiveSmallIntegerField(default=0)
    max_attempts = models.PositiveSmallIntegerField(default=5)
    is_used = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]

    @classmethod
    def issue_for_user(cls, user, purpose: str, ttl_minutes: int = 10):
        cls.objects.filter(user=user, purpose=purpose, is_used=False).update(is_used=True)
        raw_code = f"{secrets.randbelow(1_000_000):06d}"
        record = cls.objects.create(
            user=user,
            purpose=purpose,
            email=(user.email or "").strip().lower(),
            code_hash=hash_otp_code(raw_code),
            expires_at=timezone.now() + timedelta(minutes=ttl_minutes),
        )
        return record, raw_code

    def verify_code(self, raw_code: str) -> bool:
        if (
            self.is_used
            or self.attempts >= self.max_attempts
            or timezone.now() >= self.expires_at
        ):
            return False

        self.attempts += 1
        matched = secrets.compare_digest(self.code_hash, hash_otp_code(raw_code))
        if matched:
            self.is_used = True
            self.save(update_fields=["attempts", "is_used"])
            return True

        self.save(update_fields=["attempts"])
        return False