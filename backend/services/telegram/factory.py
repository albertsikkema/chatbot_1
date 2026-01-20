"""Telegram provider factory."""

from loguru import logger

from core.config import Settings

from .base import TelegramProvider
from .bot_provider import BotProvider
from .console_provider import ConsoleProvider


def create_telegram_provider(settings: Settings) -> TelegramProvider:
    """Create Telegram provider based on configuration.

    Provider selection:
    - "bot": Use Telegram Bot API (requires TELEGRAM_BOT_TOKEN)
    - "console": Log messages to console (dev mode)
    - "auto": Select based on what's configured (Bot > Console)
    """
    provider_name = settings.telegram_provider.lower()

    if provider_name == "bot":
        if not settings.telegram_bot_token:
            raise ValueError("TELEGRAM_BOT_TOKEN required when telegram_provider=bot")
        logger.info("Using Telegram Bot provider")
        return BotProvider(settings)

    if provider_name == "console":
        logger.info("Using Telegram Console provider (dev mode)")
        return ConsoleProvider(settings)

    if provider_name == "auto":
        if settings.telegram_bot_token:
            logger.info("Auto-selected Telegram Bot provider")
            return BotProvider(settings)
        logger.warning("No Telegram credentials configured, using console (dev mode)")
        return ConsoleProvider(settings)

    raise ValueError(f"Unknown telegram provider: {provider_name}")
