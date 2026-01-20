"""Resend email provider."""

import asyncio

import resend
from loguru import logger
from resend.exceptions import ResendError

from core.config import Settings

from .base import EmailMessage, EmailProvider


class ResendProvider(EmailProvider):
    """Email provider using Resend API."""

    def __init__(self, settings: Settings):
        self.settings = settings
        resend.api_key = settings.resend_api_key

    @property
    def name(self) -> str:
        return "resend"

    async def send(self, message: EmailMessage) -> bool:
        """Send email via Resend with retry for transient errors."""
        params: resend.Emails.SendParams = {
            "from": self.settings.email_from,
            "to": message.to,
            "subject": message.subject,
            "html": message.html_body,
        }
        if message.text_body:
            params["text"] = message.text_body

        max_retries = 3
        for attempt in range(max_retries):
            try:
                result = await asyncio.to_thread(resend.Emails.send, params)
                logger.info(f"Email sent via Resend: {result.get('id', 'unknown')}")
                return True
            except ResendError as e:
                error_str = str(e).lower()

                # Non-retryable configuration errors
                if any(
                    keyword in error_str
                    for keyword in [
                        "not verified",
                        "domain",
                        "invalid api key",
                        "invalid_api_key",
                        "unauthorized",
                        "forbidden",
                    ]
                ):
                    logger.error(
                        f"Resend configuration error (not retrying): {type(e).__name__} - "
                        "Check domain verification and API key at https://resend.com/domains"
                    )
                    return False

                # Retry only on rate limits or server errors
                if (
                    "rate_limit" in error_str
                    or "429" in error_str
                    or "500" in error_str
                ):
                    if attempt < max_retries - 1:
                        # Custom exponential backoff: 5s, 10s, 30s
                        retry_delays = [5, 10, 30]
                        delay = retry_delays[attempt]
                        logger.warning(
                            f"Resend transient error, retrying in {delay}s: {type(e).__name__}"
                        )
                        await asyncio.sleep(delay)
                        continue

                # Other errors (4xx client errors) - don't retry
                logger.error(f"Resend error (not retrying): {type(e).__name__}")
                return False
            except Exception as e:
                logger.error(f"Unexpected error sending via Resend: {type(e).__name__}")
                return False

        logger.error("Max retries exceeded for Resend")
        return False
