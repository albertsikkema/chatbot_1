"""Console provider for development."""

from loguru import logger

from core.config import Settings

from .base import TelegramMessage, TelegramProvider


class ConsoleProvider(TelegramProvider):
    """Development provider that logs messages to console."""

    def __init__(self, settings: Settings | None = None):
        pass

    @property
    def name(self) -> str:
        return "console"

    async def send(self, message: TelegramMessage) -> bool:
        """Log message to console instead of sending."""
        logger.warning("[DEV MODE] Telegram message not actually sent")
        logger.info(f"Chat: {message.chat_id}")
        logger.info(f"Text: {message.text}")
        return True
