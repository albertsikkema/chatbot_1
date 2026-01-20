"""GlitchTip/Sentry error tracking integration."""

import logging

import sentry_sdk
from loguru import logger
from sentry_sdk.integrations.fastapi import FastApiIntegration
from sentry_sdk.integrations.logging import LoggingIntegration
from sentry_sdk.integrations.starlette import StarletteIntegration

from core.config import settings

# Module-level flag to track if Sentry SDK is enabled
_sentry_enabled = False


def init_error_tracking() -> None:
    """Initialize GlitchTip/Sentry error tracking.

    Call this at application startup, before other initialization.
    SDK is disabled if SENTRY_DSN is not set.
    """
    global _sentry_enabled

    if not settings.sentry_dsn:
        return

    sentry_sdk.init(
        dsn=settings.sentry_dsn,
        environment=settings.sentry_environment,
        # Performance monitoring
        traces_sample_rate=settings.sentry_traces_sample_rate,
        # Privacy settings
        send_default_pii=settings.sentry_send_pii,
        # GlitchTip: disable session tracking (not supported)
        auto_session_tracking=False,
        integrations=[
            StarletteIntegration(
                transaction_style="endpoint",
                failed_request_status_codes={*range(500, 600)},
            ),
            FastApiIntegration(
                transaction_style="endpoint",
                failed_request_status_codes={*range(500, 600)},
            ),
            # Capture Loguru messages as breadcrumbs
            LoggingIntegration(
                level=logging.INFO,
                event_level=logging.ERROR,
            ),
        ],
        # Filter sensitive data before sending
        before_send=_filter_sensitive_data,
    )

    _sentry_enabled = True

    logger.info(
        f"Error tracking enabled | environment={settings.sentry_environment} | "
        f"traces_sample_rate={settings.sentry_traces_sample_rate}"
    )


def is_enabled() -> bool:
    """Check if error tracking is enabled.

    Returns:
        True if Sentry SDK was successfully initialized, False otherwise.
    """
    return _sentry_enabled


def _filter_sensitive_data(event: dict, hint: dict) -> dict | None:
    """Remove sensitive data from error events before sending."""
    # Import here to avoid circular dependency (middleware imports error_tracking)
    from middleware.logging_middleware import request_id_var

    request_id = request_id_var.get("")
    if request_id:
        event.setdefault("tags", {})["request_id"] = request_id

    # Filter sensitive headers (SDK normalizes to lowercase)
    if "request" in event and "headers" in event["request"]:
        headers = event["request"]["headers"]
        if isinstance(headers, dict):
            headers.pop("authorization", None)
            headers.pop("cookie", None)
            headers.pop("x-api-key", None)

    return event


def set_user_context(user_id: str, email: str | None = None) -> None:
    """Set user context for the current scope.

    Call this after user authentication to attach user info to errors.
    """
    user_data = {"id": user_id}
    if email:
        user_data["email"] = email
    sentry_sdk.set_user(user_data)


def clear_user_context() -> None:
    """Clear user context from the current scope."""
    sentry_sdk.set_user(None)
