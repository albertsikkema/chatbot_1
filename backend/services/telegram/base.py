"""Base classes for Telegram providers."""

from dataclasses import dataclass
from typing import Protocol


@dataclass
class TelegramMessage:
    """Telegram message data."""

    chat_id: str
    text: str
    parse_mode: str = "HTML"
    disable_notification: bool = False


class TelegramProvider(Protocol):
    """Protocol for Telegram providers."""

    async def send(self, message: TelegramMessage) -> bool:
        """Send a message. Returns True on success, False triggers retry."""
        ...

    @property
    def name(self) -> str:
        """Provider name for logging."""
        ...
