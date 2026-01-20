"""Telegram Bot API provider."""

import httpx
from loguru import logger

from core.config import Settings

from .base import TelegramMessage, TelegramProvider


class BotProvider(TelegramProvider):
    """Provider using Telegram Bot API."""

    def __init__(self, settings: Settings):
        self.settings = settings
        self.base_url = f"https://api.telegram.org/bot{settings.telegram_bot_token}"

    @property
    def name(self) -> str:
        return "bot"

    async def send(self, message: TelegramMessage) -> bool:
        """Send message via Telegram Bot API."""
        try:
            async with httpx.AsyncClient() as client:
                response = await client.post(
                    f"{self.base_url}/sendMessage",
                    json={
                        "chat_id": message.chat_id,
                        "text": message.text,
                        "parse_mode": message.parse_mode,
                        "disable_notification": message.disable_notification,
                    },
                    timeout=10.0,
                )

                if response.status_code == 200:
                    return True

                # Rate limit - retryable
                if response.status_code == 429:
                    logger.warning(f"Telegram rate limited: {response.json()}")
                    return False

                # Server error - retryable
                if response.status_code >= 500:
                    logger.warning(f"Telegram server error: {response.status_code}")
                    return False

                # Client error - not retryable
                logger.error(f"Telegram error {response.status_code}: {response.text}")
                return True  # Don't retry client errors

        except httpx.TimeoutException:
            logger.warning("Telegram request timeout")
            return False
        except Exception as e:
            logger.error(f"Telegram unexpected error: {e}")
            return True  # Don't retry unknown errors
