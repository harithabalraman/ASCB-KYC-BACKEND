import logging
from django.conf import settings
from django.core.mail import send_mail

logger = logging.getLogger(__name__)


class EmailDeliveryError(RuntimeError):
    """Raised when Django cannot send an OTP email."""


def send_otp_email(
    to_email: str,
    otp_code: str,
    purpose: str = "verification",
    ttl_minutes: int = 10,
) -> None:
    recipient = (to_email or "").strip().lower()
    if not recipient:
        raise EmailDeliveryError("Recipient email address is missing.")

    if purpose == "change_password":
        action_text = "change your password"
    elif purpose == "reset_password":
        action_text = "reset your forgotten password"
    else:
        action_text = "verify your account"

    subject = "Your KYC OTP Verification Code"
    message = (
        f"Use this 6-digit OTP to {action_text}: {otp_code}\n\n"
        f"This code expires in {ttl_minutes} minutes. Do not share it with anyone."
    )

    try:
        sent_count = send_mail(
            subject=subject,
            message=message,
            from_email=settings.DEFAULT_FROM_EMAIL,
            recipient_list=[recipient],
            fail_silently=False,
        )
    except Exception as exc:
        logger.exception("Failed to send OTP email to %s", recipient)
        raise EmailDeliveryError("Unable to send OTP email right now.") from exc

    if sent_count < 1:
        raise EmailDeliveryError("Email backend accepted zero recipients.")