import logging
import secrets
from smtplib import SMTPException
from datetime import timedelta

from django.conf import settings
from django.contrib.auth.hashers import make_password
from django.core.mail import send_mail
from django.utils import timezone

from .models import EmailVerification

logger = logging.getLogger(__name__)

EMAIL_VERIFICATION_TTL = timedelta(minutes=10)
EMAIL_VERIFICATION_RESEND_COOLDOWN = timedelta(seconds=60)
EMAIL_VERIFICATION_MAX_ATTEMPTS = 5


class EmailDeliveryError(Exception):
    pass


def issue_email_verification_code(user):
    code = f"{secrets.randbelow(1_000_000):06d}"
    now = timezone.now()
    EmailVerification.objects.update_or_create(
        user=user,
        defaults={
            "code_hash": make_password(code),
            "expires_at": now + EMAIL_VERIFICATION_TTL,
            "sent_at": None,
            "attempts": 0,
        },
    )
    send_transactional_email(
        subject="Verify your PennyPilot email",
        message=(
            f"Your PennyPilot email verification code is {code}.\n\n"
            "This code expires in 10 minutes. If you did not create an account, "
            "you can ignore this email."
        ),
        recipient=user.email,
    )
    EmailVerification.objects.filter(user=user).update(sent_at=timezone.now())


def send_transactional_email(subject, message, recipient):
    try:
        sent = send_mail(
            subject=subject,
            message=message,
            from_email=settings.DEFAULT_FROM_EMAIL,
            recipient_list=[recipient],
            fail_silently=False,
        )
    except (OSError, SMTPException) as exc:
        logger.exception("Could not send transactional email.")
        raise EmailDeliveryError from exc

    if sent != 1:
        logger.error("Email backend did not send the transactional email.")
        raise EmailDeliveryError
