"""Meilisearch client wrapper with async support."""

import meilisearch
from loguru import logger

from core.config import settings

_client: meilisearch.Client | None = None


def get_meilisearch_client() -> meilisearch.Client:
    """Get or create Meilisearch client."""
    global _client
    if _client is None:
        _client = meilisearch.Client(
            settings.meilisearch_url,
            settings.meilisearch_master_key,
        )
        logger.info(f"Connected to Meilisearch at {settings.meilisearch_url}")
    return _client


async def init_meilisearch() -> None:
    """Initialize Meilisearch indexes and settings.

    Fails gracefully if Meilisearch is not available - search features
    will be unavailable but the app will still start.
    """
    try:
        client = get_meilisearch_client()

        # Check if index exists before creating
        try:
            client.get_index("documents")
            logger.debug("Documents index already exists")
        except meilisearch.errors.MeilisearchApiError:
            # Index doesn't exist, create it
            client.create_index("documents", {"primaryKey": "id"})
            logger.info("Created 'documents' index")

        # Configure index settings
        index = client.index("documents")

        # Build index settings
        index_settings = {
            "searchableAttributes": ["title", "content", "metadata"],
            "filterableAttributes": ["id", "user_id", "type", "created_at"],
            "sortableAttributes": ["created_at", "title"],
        }

        # Configure embedder for hybrid search only if OpenAI API key is available
        if settings.openai_api_key:
            index_settings["embedders"] = {
                "default": {
                    "source": "openAi",
                    "apiKey": settings.openai_api_key,
                    "model": settings.embedding_model,
                    "documentTemplate": (
                        "A document titled '{{doc.title}}' with content: {{doc.content}}"
                    ),
                }
            }
            logger.info("Configured 'documents' index settings with OpenAI embedder")
        else:
            logger.warning(
                "OpenAI API key not configured - hybrid search (embeddings) disabled. "
                "Only keyword search will be available."
            )

        index.update_settings(index_settings)
        logger.info("Configured 'documents' index settings")

    except meilisearch.errors.MeilisearchCommunicationError:
        logger.warning(
            "Meilisearch not available - document search features will be disabled. "
            f"Ensure Meilisearch is running at {settings.meilisearch_url}"
        )


def close_meilisearch() -> None:
    """Close Meilisearch client."""
    global _client
    _client = None
    logger.info("Meilisearch client closed")
