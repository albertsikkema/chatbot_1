"""Document search service with hybrid search capabilities."""

from datetime import UTC, datetime
from typing import Any
from uuid import uuid4

from loguru import logger

from core.config import settings
from services.search.client import get_meilisearch_client


class SearchService:
    """Service for document indexing and hybrid search.

    Note: Uses the official Meilisearch Python SDK, which is synchronous.
    Methods are declared as async for API consistency, but operations
    will block the async event loop. For high-traffic scenarios, consider:
    1. Running operations in a thread pool via asyncio.run_in_executor()
    2. Using an async Meilisearch client if available
    3. Offloading indexing to background tasks
    """

    def __init__(self):
        self.client = get_meilisearch_client()
        self.index = self.client.index("documents")

    @staticmethod
    def _sanitize_filter_value(value: str) -> str:
        """Sanitize value for use in Meilisearch filter to prevent injection.

        Meilisearch uses single quotes in filter syntax. We escape single quotes
        by doubling them, similar to SQL escaping.

        Args:
            value: The value to sanitize

        Returns:
            Sanitized value safe for use in filter strings
        """
        return value.replace("'", "''")

    async def index_document(
        self,
        user_id: str,
        title: str,
        content: str,
        doc_type: str = "text",
        metadata: dict[str, Any] | None = None,
    ) -> str:
        """Index a document for search. Returns document ID."""
        doc_id = str(uuid4())

        document = {
            "id": doc_id,
            "user_id": user_id,
            "title": title,
            "content": content,
            "type": doc_type,
            "metadata": metadata or {},
            "created_at": datetime.now(UTC).timestamp(),
        }

        task = self.index.add_documents([document])
        logger.info(
            f"Indexed document {doc_id} for user {user_id}, task: {task.task_uid}"
        )

        return doc_id

    async def search(
        self,
        user_id: str,
        query: str,
        limit: int = 10,
        semantic_ratio: float = 0.5,
        doc_type: str | None = None,
    ) -> list[dict]:
        """
        Perform hybrid search (keyword + semantic).

        Args:
            user_id: Filter to user's documents
            query: Search query
            limit: Max results
            semantic_ratio: 0.0 = keyword only, 1.0 = semantic only, 0.5 = balanced
            doc_type: Optional filter by document type

        Returns:
            List of matching documents with scores
        """
        filters = [f"user_id = '{self._sanitize_filter_value(user_id)}'"]
        if doc_type:
            filters.append(f"type = '{self._sanitize_filter_value(doc_type)}'")

        search_params = {
            "filter": " AND ".join(filters),
            "limit": limit,
            "showRankingScore": True,
        }

        # Only use hybrid search if OpenAI API key is configured
        if settings.openai_api_key:
            search_params["hybrid"] = {
                "embedder": "default",
                "semanticRatio": semantic_ratio,
            }

        results = self.index.search(query, search_params)

        return results.get("hits", [])

    async def search_for_context(
        self,
        user_id: str,
        query: str,
        limit: int | None = None,
        max_total_chars: int | None = None,
        max_content_per_doc: int | None = None,
    ) -> str:
        """Search documents and format as context for chat.

        Returns formatted string with document ID, title, content, and relevance score
        optimized for LLM consumption, respecting total character budget.

        Args:
            user_id: User to search documents for
            query: Search query
            limit: Max number of documents to return (defaults to RAG_DOCUMENT_LIMIT setting)
            max_total_chars: Maximum total characters across all results (defaults to RAG_MAX_CHARS)
            max_content_per_doc: Max characters per document (defaults to RAG_MAX_CONTENT_PER_DOC)

        Returns:
            Formatted context string with document IDs, titles, relevance scores, and content
        """
        # Use settings defaults if not provided
        if limit is None:
            limit = settings.rag_document_limit
        if max_total_chars is None:
            max_total_chars = settings.rag_max_chars
        if max_content_per_doc is None:
            max_content_per_doc = settings.rag_max_content_per_doc

        results = await self.search(
            user_id=user_id,
            query=query,
            limit=limit,
            semantic_ratio=0.7,  # Favor semantic for RAG
        )

        if not results:
            return ""

        context_parts = ["Relevant documents:"]
        chars_used = len(context_parts[0])

        for i, doc in enumerate(results, 1):
            doc_id = doc.get("id", "unknown")
            title = doc.get("title", "Untitled")
            content = doc.get("content", "")
            score = doc.get("_rankingScore", 0.0)

            # Calculate available space for this document
            header = f"\n[{i}] {title} (ID: {doc_id}, Relevance: {score:.2f})\n"
            available = max_total_chars - chars_used - len(header)

            if available <= 100:  # Stop if we're out of budget
                logger.debug(
                    f"Reached character budget ({max_total_chars}), "
                    f"included {i - 1}/{len(results)} documents"
                )
                break

            # Truncate content to fit budget and per-document limit
            max_content = min(max_content_per_doc, available)
            truncated = (
                content[:max_content] + "..." if len(content) > max_content else content
            )

            doc_text = header + truncated
            context_parts.append(doc_text)
            chars_used += len(doc_text)

        return "\n".join(context_parts)

    async def delete_document(self, doc_id: str, user_id: str) -> bool:
        """Delete a document. Returns True if deleted."""
        # Verify ownership first
        results = self.index.search(
            "",
            {
                "filter": (
                    f"id = '{self._sanitize_filter_value(doc_id)}' AND "
                    f"user_id = '{self._sanitize_filter_value(user_id)}'"
                ),
                "limit": 1,
            },
        )

        if not results.get("hits"):
            return False

        self.index.delete_document(doc_id)
        logger.info(f"Deleted document {doc_id}")
        return True

    async def list_documents(
        self,
        user_id: str,
        limit: int = 50,
        offset: int = 0,
    ) -> list[dict]:
        """List user's indexed documents."""
        results = self.index.get_documents(
            {
                "filter": f"user_id = '{self._sanitize_filter_value(user_id)}'",
                "limit": limit,
                "offset": offset,
                "fields": ["id", "title", "type", "created_at"],
            }
        )
        return results.results
