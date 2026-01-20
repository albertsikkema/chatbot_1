"""Console email provider for development."""

from loguru import logger

from core.config import Settings

from .base import EmailMessage, EmailProvider


class ConsoleProvider(EmailProvider):
    """Development provider that logs emails to console."""

    def __init__(self, settings: Settings | None = None):
        """Initialize console provider.

        Args:
            settings: Settings instance (not used but accepted for API consistency)
        """
        # Settings not used but accepted for consistency with other providers
        pass

    @property
    def name(self) -> str:
        return "console"

    async def send(self, message: EmailMessage) -> bool:
        """Log email to console instead of sending."""
        logger.warning("[DEV MODE] Email not actually sent")
        logger.info(f"To: {message.to}")
        logger.info(f"Subject: {message.subject}")
        logger.info(f"Body:\n{message.html_body}")
        return True
