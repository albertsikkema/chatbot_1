"""Email service package.

Usage:
    from services.email import send_magic_link_email, start_email_queue, stop_email_queue

    # At app startup:
    await start_email_queue()

    # Send emails (queued automatically):
    await send_magic_link_email("user@example.com", "https://...")

    # At app shutdown:
    await stop_email_queue()
"""

from html import escape

from core.config import settings

from .base import EmailMessage
from .factory import create_email_provider
from .queue import EmailQueue

# Module-level queue instance (initialized on first start)
_email_queue: EmailQueue | None = None


async def start_email_queue() -> None:
    """Initialize and start the email queue. Call at app startup."""
    global _email_queue
    if _email_queue is not None:
        return
    provider = create_email_provider(settings)
    _email_queue = EmailQueue(provider)
    await _email_queue.start()


async def stop_email_queue() -> None:
    """Stop the email queue gracefully. Call at app shutdown."""
    global _email_queue
    if _email_queue is not None:
        await _email_queue.stop()
        _email_queue = None


async def send_magic_link_email(email: str, magic_link: str) -> bool:
    """Send a magic link email to the user.

    The email is queued and sent asynchronously. Returns True immediately
    after queueing (actual delivery happens in background).
    """
    if _email_queue is None:
        # Fallback: create provider directly if queue not started
        from loguru import logger

        logger.warning("Email queue not started, sending directly")
        provider = create_email_provider(settings)
        message = _create_magic_link_message(email, magic_link)
        return await provider.send(message)

    message = _create_magic_link_message(email, magic_link)
    await _email_queue.enqueue(message)
    return True


def _create_magic_link_message(email: str, magic_link: str) -> EmailMessage:
    """Create magic link email message with XSS-safe HTML escaping."""
    app_name_escaped = escape(settings.app_name)
    magic_link_escaped = escape(magic_link)

    return EmailMessage(
        to=email,
        subject="Your login link",
        html_body=f"""
        <h2>Login to {app_name_escaped}</h2>
        <p>Click the link below to log in. This link expires in 15 minutes.</p>
        <p><a href="{magic_link_escaped}">Log in to {app_name_escaped}</a></p>
        <p>If you didn't request this link, you can safely ignore this email.</p>
        <p><small>Link: {magic_link_escaped}</small></p>
        """,
        text_body=f"Login to {settings.app_name}\n\nClick this link to log in: {magic_link}\n\nThis link expires in 15 minutes.",
    )


__all__ = [
    "send_magic_link_email",
    "start_email_queue",
    "stop_email_queue",
    "EmailMessage",
]
