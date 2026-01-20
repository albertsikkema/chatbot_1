"""PydanticAI agent configuration for chat."""

from dataclasses import dataclass

from loguru import logger
from pydantic_ai import Agent, RunContext

from core.config import settings
from services.search import SearchService


@dataclass
class ChatDeps:
    """Dependencies injected into the chat agent."""

    user_id: str
    session_id: str | None = None


# Lazy agent initialization to avoid import-time errors when API key is not set
_chat_agent: Agent | None = None

# Shared search service instance to avoid creating connections per tool call
_search_service: SearchService | None = None


def get_search_service() -> SearchService:
    """Get the shared search service instance."""
    global _search_service
    if _search_service is None:
        _search_service = SearchService()
    return _search_service


def get_chat_agent() -> Agent:
    """Get the chat agent, creating it lazily on first use."""
    global _chat_agent
    if _chat_agent is None:
        if not settings.openai_api_key:
            raise RuntimeError(
                "OpenAI API key not configured. Set OPENAI_API_KEY environment variable."
            )
        _chat_agent = Agent(
            f"openai:{settings.openai_model}",
            deps_type=ChatDeps,
            system_prompt=(
                "You are a helpful AI assistant. Be concise, accurate, and helpful. "
                "If you don't know something, say so honestly.\n\n"
                "You have access to a search tool that can retrieve relevant documents "
                "from the user's personal knowledge base. Use it when the user asks about "
                "information that might be in their documents, or when you need context "
                "to provide a better answer."
            ),
        )

        @_chat_agent.tool
        async def search_documents(ctx: RunContext[ChatDeps], query: str) -> str:
            """Search the user's documents for relevant information.

            Use this tool when the user asks about information that might be stored
            in their documents, or when you need additional context to answer.

            Args:
                ctx: The run context with user_id
                query: The search query to find relevant documents

            Returns:
                Formatted context from matching documents, or empty string if no matches
            """
            try:
                # Use shared SearchService instance to avoid resource leaks
                search_service = get_search_service()
                return await search_service.search_for_context(
                    user_id=ctx.deps.user_id,
                    query=query,
                    # Uses defaults from settings: rag_document_limit, rag_max_chars, etc.
                )
            except Exception as e:
                # Log the error but don't crash the agent - allow graceful degradation
                logger.warning(
                    f"Document search failed for user {ctx.deps.user_id}: {type(e).__name__}"
                )
                # Return empty string so agent continues without search results
                return ""

    return _chat_agent
