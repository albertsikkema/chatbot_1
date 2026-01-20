import asyncio
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from loguru import logger

# LOCAL: Remove for local apps
from slowapi.middleware import SlowAPIMiddleware

# LOCAL: Remove for local apps
from auth import (
    cleanup_expired_magic_tokens,
    cleanup_expired_sessions,
)
from core.config import settings
from core.database import close_db, init_db
from core.error_tracking import init_error_tracking
from core.logging_config import setup_logging

# LOCAL: Remove for local apps
from core.rate_limiting import limiter
from middleware.logging_middleware import LoggingMiddleware

# LOCAL: Remove for local apps
from routers import auth_router, chat_router, documents_router, users_router
from services import admin_notify
from services.email import start_email_queue, stop_email_queue

# DISABLE SEARCH/DOCUMENTS: Comment out the next line to disable search/documents
from services.search import close_meilisearch, init_meilisearch
from services.telegram import start_telegram_queue, stop_telegram_queue

# Initialize logging before creating the app
setup_logging()


# LOCAL: Remove this entire function for local apps
async def periodic_cleanup(interval_hours: int = 1):
    """Background task to clean up expired sessions and tokens."""
    while True:
        await asyncio.sleep(interval_hours * 60 * 60)
        try:
            await cleanup_expired_sessions()
            await cleanup_expired_magic_tokens()
        except Exception as e:
            logger.error(f"Cleanup task failed: {type(e).__name__}")
            await admin_notify.telegram(f"⚠️ Cleanup task failed: {type(e).__name__}")


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Manage application lifespan events."""
    # Initialize error tracking first (before other services)
    init_error_tracking()

    # Startup
    logger.info("Starting application...")
    await init_db()

    # DISABLE SEARCH/DOCUMENTS: Comment out the next line to disable search/documents
    await init_meilisearch()

    await start_email_queue()
    await start_telegram_queue()

    # Start background cleanup task for expired sessions and tokens
    # LOCAL: Remove for local apps
    cleanup_task = asyncio.create_task(periodic_cleanup())

    yield

    # Shutdown
    logger.info("Shutting down application...")
    # LOCAL: Remove cleanup_task handling (next 5 lines) for local apps
    cleanup_task.cancel()
    try:
        await cleanup_task
    except asyncio.CancelledError:
        pass
    await stop_telegram_queue()
    await stop_email_queue()

    # DISABLE SEARCH/DOCUMENTS: Comment out the next line to disable search/documents
    close_meilisearch()  # immediate close, not async

    await close_db()


app = FastAPI(
    title=settings.app_name,
    version="0.1.0",
    description="Backend API service",
    lifespan=lifespan,
)

# Configure rate limiting
# LOCAL: Remove for local apps
app.state.limiter = limiter
# Add rate limiting middleware (must be added before logging middleware)
# Middleware executes in reverse order: logging -> rate limiting -> handler
# LOCAL: Remove for local apps
app.add_middleware(SlowAPIMiddleware)

# Add logging middleware (outermost, executes first)
app.add_middleware(LoggingMiddleware)

# Add CORS middleware
app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        settings.frontend_url,
        "http://localhost:5173",  # Vite dev server
        "http://localhost:8080",  # Alternative backend port
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Add routers
# LOCAL: Remove next 2 lines for local apps
app.include_router(auth_router)
app.include_router(users_router)

# DISABLE CHAT: Comment out the next line to disable chat endpoints
app.include_router(chat_router)

# DISABLE SEARCH/DOCUMENTS: Comment out the next line to disable search/documents endpoints
app.include_router(documents_router)


@app.get("/")
def read_root(request: Request):
    logger.debug("Root endpoint accessed")
    return {"Hello": "World"}


@app.get("/health")
# LOCAL: Remove this decorator for local apps
@limiter.exempt
async def health_check(request: Request):
    """Health check endpoint with database status."""
    from core.database import client

    is_healthy = False
    if client:
        try:
            # Timeout after 5 seconds to prevent blocking
            await asyncio.wait_for(client.admin.command("ping"), timeout=5.0)
            is_healthy = True
        except TimeoutError:
            logger.warning("Database health check timed out")
        except Exception as e:
            logger.warning(f"Database health check failed: {type(e).__name__}")

    logger.debug("Health check requested")
    return {"status": "healthy" if is_healthy else "unhealthy"}
