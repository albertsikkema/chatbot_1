"""SMTP email provider (iCloud, Gmail, etc.)."""

import asyncio
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText

import aiosmtplib
from aiosmtplib.errors import (
    SMTPAuthenticationError,
    SMTPConnectError,
    SMTPRecipientsRefused,
    SMTPSenderRefused,
    SMTPTimeoutError,
)
from loguru import logger

from core.config import Settings

from .base import EmailMessage, EmailProvider


class SMTPProvider(EmailProvider):
    """Email provider using SMTP (iCloud, Gmail, etc.)."""

    def __init__(self, settings: Settings):
        self.settings = settings

    @property
    def name(self) -> str:
        return "smtp"

    async def send(self, message: EmailMessage) -> bool:
        """Send email via SMTP with retry for connection errors."""
        # Build multipart message
        msg = MIMEMultipart("alternative")
        msg["From"] = self.settings.email_from
        msg["To"] = message.to
        msg["Subject"] = message.subject

        if message.text_body:
            msg.attach(MIMEText(message.text_body, "plain", "utf-8"))
        msg.attach(MIMEText(message.html_body, "html", "utf-8"))

        max_retries = 3
        for attempt in range(max_retries):
            try:
                await aiosmtplib.send(
                    msg,
                    hostname=self.settings.smtp_hostname,
                    port=self.settings.smtp_port,
                    username=self.settings.smtp_username,
                    password=self.settings.smtp_password,
                    use_tls=self.settings.smtp_use_tls,
                    start_tls=self.settings.smtp_start_tls,
                    timeout=30,
                )
                logger.info("Email sent via SMTP")
                return True
            except SMTPAuthenticationError:
                logger.error(
                    "SMTP authentication failed - check SMTP_USERNAME and SMTP_PASSWORD. "
                    "For iCloud, use app-specific password from appleid.apple.com"
                )
                return False  # Don't retry auth failures
            except SMTPSenderRefused:
                logger.error(
                    f"SMTP sender refused: {self.settings.email_from} - "
                    f"EMAIL_FROM must match your SMTP username ({self.settings.smtp_username}). "
                    f"For iCloud, use: yourname@icloud.com"
                )
                return False  # Don't retry sender errors
            except SMTPRecipientsRefused:
                logger.error(
                    f"SMTP recipient refused: {message.to} - check email address is valid"
                )
                return False  # Don't retry invalid recipient
            except (SMTPConnectError, SMTPTimeoutError) as e:
                if attempt < max_retries - 1:
                    # Custom exponential backoff: 5s, 10s, 30s
                    retry_delays = [5, 10, 30]
                    delay = retry_delays[attempt]
                    logger.warning(
                        f"SMTP connection error, retrying in {delay}s: {type(e).__name__}"
                    )
                    await asyncio.sleep(delay)
                    continue
                logger.error(
                    f"SMTP connection failed after retries: {type(e).__name__}"
                )
                return False
            except Exception as e:
                logger.error(f"Unexpected SMTP error: {type(e).__name__}")
                return False

        return False
