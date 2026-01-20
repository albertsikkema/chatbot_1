"""HTTP request/response logging middleware with request tracking."""

import time
import uuid
from collections.abc import Callable
from contextvars import ContextVar

import sentry_sdk
from loguru import logger
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import Response

from core.error_tracking import is_enabled as sentry_enabled

# Context variable to store request ID for the current request
request_id_var: ContextVar[str] = ContextVar("request_id", default="")


class LoggingMiddleware(BaseHTTPMiddleware):
    """Middleware that logs HTTP requests and responses with request IDs."""

    async def dispatch(
        self, request: Request, call_next: Callable[[Request], Response]
    ) -> Response:
        # Generate unique request ID for correlation
        request_id = str(uuid.uuid4())[:8]

        # Store request ID in context for access throughout the request
        request_id_var.set(request_id)

        # Tag request ID in Sentry scope for error correlation (only if enabled)
        if sentry_enabled():
            sentry_sdk.set_tag("request_id", request_id)

        # Extract request info
        method = request.method
        path = request.url.path
        query = str(request.query_params) if request.query_params else ""
        client_ip = request.client.host if request.client else "unknown"

        # Log incoming request
        log_message = f"[{request_id}] {method} {path}"
        if query:
            log_message += f"?{query}"
        log_message += f" | client={client_ip}"

        logger.info(log_message)

        # Process request and measure time
        start_time = time.perf_counter()
        response = await call_next(request)
        process_time_ms = (time.perf_counter() - start_time) * 1000

        # Log response
        status_code = response.status_code
        response_log = (
            f"[{request_id}] {method} {path} | "
            f"status={status_code} | "
            f"time={process_time_ms:.2f}ms"
        )

        # Choose log level based on status code and response time
        if status_code >= 500:
            logger.error(response_log)
        elif status_code >= 400:
            logger.warning(response_log)
        elif process_time_ms > 1000:  # pragma: no cover
            logger.warning(f"{response_log} | SLOW REQUEST")
        else:
            logger.info(response_log)

        # Add request ID to response headers for client correlation
        response.headers["X-Request-ID"] = request_id

        return response
