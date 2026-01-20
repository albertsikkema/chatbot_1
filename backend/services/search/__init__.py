"""Search service using Meilisearch for RAG."""

from services.search.client import close_meilisearch, init_meilisearch
from services.search.service import SearchService


def get_search_service() -> SearchService:
    """Dependency for search service."""
    return SearchService()


__all__ = [
    "SearchService",
    "get_search_service",
    "init_meilisearch",
    "close_meilisearch",
]
