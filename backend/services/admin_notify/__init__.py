"""Admin notification service - orchestration layer.

Usage:
    from services import admin_notify

    await admin_notify.telegram("New user registered: user@example.com")
    await admin_notify.email("New user registered: user@example.com")

Context is automatically added: app name, environment, timestamp.
"""

from datetime import UTC, datetime
from html import escape

from loguru import logger

from core.config import settings
from services.email.base import EmailMessage
from services.telegram import send_message as _send_telegram


def _get_environment_emoji() -> str:
    """Get emoji indicator for current environment."""
    env = settings.sentry_environment.lower()
    if env == "production":
        return "🚀"  # Production (live/launched)
    elif env == "staging":
        return "🧪"  # Staging (testing)
    else:
        return "💻"  # Development (coding)


def _get_timestamp() -> str:
    """Get current timestamp in UTC."""
    return datetime.now(UTC).strftime("%Y-%m-%d %H:%M UTC")


async def telegram(text: str, *, silent: bool = False) -> bool:
    """Send admin notification via Telegram with automatic context.

    Automatically adds: environment indicator, app name, and timestamp.

    Args:
        text: Your notification message (HTML formatting supported)
        silent: If True, send without notification sound

    Returns:
        True after queueing

    Example:
        await admin_notify.telegram("New user registered: user@example.com")
    """
    env_emoji = _get_environment_emoji()
    timestamp = _get_timestamp()

    # Build formatted message with context
    formatted = (
        f"{env_emoji} <b>{escape(settings.app_name)}</b>\n"
        f"{text}\n"
        f"🕐 <code>{timestamp}</code>"
    )

    return await _send_telegram(formatted, silent=silent)


async def email(text: str, *, subject: str | None = None) -> bool:
    """Send admin notification via email with automatic context.

    Automatically adds: app name and timestamp.

    Args:
        text: Your notification message (plain text)
        subject: Optional subject (defaults to "[AppName] Admin Notification")

    Returns:
        True after queueing, False if admin email not configured

    Example:
        await admin_notify.email("New user registered: user@example.com")
    """
    if not settings.admin_email:
        logger.debug("ADMIN_EMAIL not configured, skipping email notification")
        return False

    # Import at runtime to get current queue state (not at module load time)
    from services import email as email_service

    if email_service._email_queue is None:
        logger.warning("Email queue not started, notification dropped")
        return False

    timestamp = _get_timestamp()

    # Build formatted message with context
    formatted_text = f"[{settings.app_name}]\n\n{text}\n\nTime: {timestamp}"
    formatted_html = f"<p><strong>[{escape(settings.app_name)}]</strong></p><p>{escape(text)}</p><p><small>Time: {timestamp}</small></p>"

    message = EmailMessage(
        to=settings.admin_email,
        subject=subject or f"[{settings.app_name}] Admin Notification",
        html_body=formatted_html,
        text_body=formatted_text,
    )
    await email_service._email_queue.enqueue(message)
    return True


__all__ = ["telegram", "email"]
