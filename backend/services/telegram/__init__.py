"""Telegram service package.

Usage:
    from services.telegram import send_message, start_telegram_queue, stop_telegram_queue

    # At app startup:
    await start_telegram_queue()

    # Send messages (queued automatically):
    await send_message("Hello from the server!")

    # At app shutdown:
    await stop_telegram_queue()
"""

from core.config import settings

from .base import TelegramMessage
from .factory import create_telegram_provider
from .queue import TelegramQueue

# Module-level queue instance (initialized on first start)
_telegram_queue: TelegramQueue | None = None


async def start_telegram_queue() -> None:
    """Initialize and start the Telegram queue. Call at app startup."""
    global _telegram_queue
    if _telegram_queue is not None:
        return
    provider = create_telegram_provider(settings)
    _telegram_queue = TelegramQueue(provider)
    await _telegram_queue.start()


async def stop_telegram_queue() -> None:
    """Stop the Telegram queue gracefully. Call at app shutdown."""
    global _telegram_queue
    if _telegram_queue is not None:
        await _telegram_queue.stop()
        _telegram_queue = None


async def send_message(
    text: str,
    *,
    chat_id: str | None = None,
    silent: bool = False,
) -> bool:
    """Send a Telegram message.

    Args:
        text: Message text (supports HTML formatting)
        chat_id: Target chat ID (defaults to TELEGRAM_CHAT_ID from settings)
        silent: If True, send without notification sound

    Returns:
        True after queueing (delivery happens async)
    """
    target_chat = chat_id or settings.telegram_chat_id

    if not target_chat:
        from loguru import logger

        logger.warning("No Telegram chat_id configured, message dropped")
        return False

    if _telegram_queue is None:
        from loguru import logger

        logger.warning("Telegram queue not started, sending directly")
        provider = create_telegram_provider(settings)
        message = TelegramMessage(
            chat_id=target_chat,
            text=text,
            disable_notification=silent,
        )
        return await provider.send(message)

    message = TelegramMessage(
        chat_id=target_chat,
        text=text,
        disable_notification=silent,
    )
    await _telegram_queue.enqueue(message)
    return True


__all__ = [
    "send_message",
    "start_telegram_queue",
    "stop_telegram_queue",
    "TelegramMessage",
]
