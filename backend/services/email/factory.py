"""Email provider factory."""

from loguru import logger

from core.config import Settings

from .base import EmailProvider
from .console_provider import ConsoleProvider
from .resend_provider import ResendProvider
from .smtp_provider import SMTPProvider


def create_email_provider(settings: Settings) -> EmailProvider:
    """Create email provider based on configuration.

    Provider selection (mutually exclusive):
    - "resend": Use Resend API (requires RESEND_API_KEY)
    - "smtp": Use SMTP server (requires SMTP_HOSTNAME, SMTP_USERNAME)
    - "console": Log emails to console (dev mode)
    - "auto": Select based on what's configured (Resend > SMTP > Console)
    """
    provider_name = settings.email_provider.lower()

    if provider_name == "resend":
        if not settings.resend_api_key:
            raise ValueError("RESEND_API_KEY required when email_provider=resend")
        logger.info("Using Resend email provider")
        return ResendProvider(settings)

    if provider_name == "smtp":
        if not settings.smtp_hostname or not settings.smtp_username:
            raise ValueError(
                "SMTP_HOSTNAME and SMTP_USERNAME required when email_provider=smtp"
            )
        logger.info("Using SMTP email provider")
        return SMTPProvider(settings)

    if provider_name == "console":
        logger.info("Using Console email provider (dev mode)")
        return ConsoleProvider(settings)

    if provider_name == "auto":
        if settings.resend_api_key:
            logger.info("Auto-selected Resend email provider")
            return ResendProvider(settings)
        if settings.smtp_hostname and settings.smtp_username:
            logger.info("Auto-selected SMTP email provider")
            return SMTPProvider(settings)
        logger.warning("No email provider configured, using console (dev mode)")
        return ConsoleProvider(settings)

    raise ValueError(f"Unknown email provider: {provider_name}")
