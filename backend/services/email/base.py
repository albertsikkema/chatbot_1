"""Base classes for email providers."""

from dataclasses import dataclass
from typing import Protocol


@dataclass
class EmailMessage:
    """Email message data."""

    to: str
    subject: str
    html_body: str
    text_body: str | None = None


class EmailProvider(Protocol):
    """Protocol for email providers."""

    async def send(self, message: EmailMessage) -> bool:
        """Send an email. Returns True on success."""
        ...

    @property
    def name(self) -> str:
        """Provider name for logging."""
        ...
