"""Rate limiting utilities for SlowAPI integration.

This module provides utility functions for rate limiting, including
proxy-aware client IP extraction and limiter configuration.
"""

from fastapi import Request
from slowapi import Limiter

from core.config import settings


def get_real_ip(request: Request) -> str:
    """Get client IP considering X-Forwarded-For and X-Real-IP headers.

    When behind a reverse proxy (nginx, load balancer), use forwarded headers
    to get the real client IP instead of the proxy's IP.

    Warning: Only enable this if you control the proxy and trust these headers.
    Untrusted X-Forwarded-For can be spoofed by malicious clients.

    Args:
        request: The FastAPI request object

    Returns:
        The client's IP address as a string
    """
    # Check for X-Forwarded-For header (standard for proxies)
    forwarded = request.headers.get("X-Forwarded-For")
    if forwarded:
        # Take first IP in chain (original client)
        return forwarded.split(",")[0].strip()

    # Check for X-Real-IP header (nginx specific)
    real_ip = request.headers.get("X-Real-IP")
    if real_ip:
        return real_ip

    # Fallback to direct connection IP
    return request.client.host if request.client else "unknown"


def create_limiter() -> Limiter:
    """Create the rate limiter instance with settings from config.

    Uses fixed-window strategy with per-IP tracking.
    For Caddy/nginx reverse proxy deployments, uses get_real_ip to extract
    the client IP from X-Forwarded-For or X-Real-IP headers.

    Returns:
        Configured Limiter instance
    """
    # Use get_real_ip for Caddy reverse proxy deployments
    # This extracts client IP from X-Forwarded-For / X-Real-IP headers
    return Limiter(
        key_func=get_real_ip,
        default_limits=[settings.rate_limit_default],
        headers_enabled=settings.rate_limit_headers_enabled,
        strategy="fixed-window",
    )


# Global limiter instance - reuse across the application
limiter = create_limiter()
