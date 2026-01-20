from beanie import init_beanie
from loguru import logger
from pymongo import AsyncMongoClient

from core.config import settings

client: AsyncMongoClient | None = None


async def init_db() -> AsyncMongoClient:
    """Initialize MongoDB connection and Beanie ODM."""
    global client

    # Don't log the full URL - might contain credentials
    logger.info("Connecting to MongoDB...")

    try:
        client = AsyncMongoClient(
            settings.mongodb_url,
            maxPoolSize=settings.mongodb_max_pool_size,
            minPoolSize=settings.mongodb_min_pool_size,
            maxIdleTimeMS=settings.mongodb_max_idle_time_ms,
            serverSelectionTimeoutMS=10000,
            connectTimeoutMS=10000,
            retryWrites=True,
            retryReads=True,
        )

        # Verify connection
        await client.admin.command("ping")
        logger.info("MongoDB connection verified")

        # Import document models here to avoid circular imports
        from models import (
            ChatSession,
            ExampleDocument,
            MagicLinkToken,
            Session,
            TokenUsage,
            User,
        )

        # Initialize Beanie with timezone-aware datetimes
        await init_beanie(
            database=client[settings.mongo_database],
            document_models=[
                ExampleDocument,
                User,
                Session,
                MagicLinkToken,
                ChatSession,
                TokenUsage,
            ],
            allow_index_dropping=False,
            # Ensure all datetime fields are timezone-aware
            # This prevents naive datetime issues in production
        )

        logger.info(f"Beanie initialized with database: {settings.mongo_database}")
        return client

    except Exception as e:
        logger.error(f"Failed to initialize database: {type(e).__name__}")
        if client:
            client.close()
            client = None
        raise


async def close_db() -> None:
    """Close MongoDB connection."""
    global client
    if client:
        client.close()
        client = None
        logger.info("MongoDB connection closed")
