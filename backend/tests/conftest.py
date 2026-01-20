from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from beanie import init_beanie
from fastapi import HTTPException
from fastapi.testclient import TestClient
from loguru import logger
from mongomock_motor import AsyncMongoMockClient

from models import ExampleDocument, MagicLinkToken, Session, User


@pytest.fixture(scope="session", autouse=True)
def disable_logging():
    """Disable loguru logging during tests."""
    logger.disable("main")
    logger.disable("core")
    logger.disable("middleware")
    logger.disable("auth")
    logger.disable("routers")
    logger.disable("services")
    yield
    logger.enable("main")
    logger.enable("core")
    logger.enable("middleware")
    logger.enable("auth")
    logger.enable("routers")
    logger.enable("services")


@pytest.fixture
async def mock_db():
    """Initialize Beanie with mock MongoDB for testing."""
    from models.chat import ChatSession, TokenUsage

    mock_client = AsyncMongoMockClient()
    await init_beanie(
        database=mock_client["test_db"],
        document_models=[
            ExampleDocument,
            User,
            Session,
            MagicLinkToken,
            ChatSession,
            TokenUsage,
        ],
    )

    # Inject mock client into the database module for health checks
    import core.database

    core.database.client = mock_client

    yield mock_client

    # Cleanup
    await ExampleDocument.delete_all()
    await User.delete_all()
    await Session.delete_all()
    await MagicLinkToken.delete_all()
    await ChatSession.delete_all()
    await TokenUsage.delete_all()
    core.database.client = None


async def mock_send_email(email: str, magic_link: str) -> bool:
    """Mock email sender that always succeeds."""
    return True


async def mock_admin_notify_telegram(text: str, *, silent: bool = False) -> bool:
    """Mock admin telegram notification that always succeeds."""
    return True


async def mock_admin_notify_email(text: str, *, subject: str | None = None) -> bool:
    """Mock admin email notification that always succeeds."""
    return True


def mock_token_usage_aggregate(*args, **kwargs):
    """Mock TokenUsage aggregation since mongomock doesn't support $sum operator."""

    class MockAggregationCursor:
        async def to_list(self):
            # Return empty list - service handles this case gracefully
            return []

    return MockAggregationCursor()


async def mock_init_meilisearch() -> None:
    """Mock Meilisearch initialization - does nothing."""
    pass


def mock_get_meilisearch_client():
    """Mock Meilisearch client that doesn't connect to real instance."""
    mock_client = MagicMock()
    mock_index = MagicMock()

    # Mock index operations
    mock_index.add_documents.return_value = MagicMock(task_uid="mock_task_123")
    mock_index.search.return_value = {"hits": [], "estimatedTotalHits": 0}
    mock_index.get_documents.return_value = MagicMock(results=[])
    mock_index.delete_document.return_value = None
    mock_index.update_settings.return_value = None

    # Mock client methods
    mock_client.index.return_value = mock_index
    mock_client.create_index.return_value = None

    return mock_client


def mock_get_chat_agent():
    """Mock PydanticAI chat agent that doesn't call OpenAI API."""
    mock_agent = MagicMock()

    # Mock run() method for non-streaming chat
    mock_result = MagicMock()
    mock_result.output = "This is a mock response from the AI."

    # usage() should return a simple object with attributes
    mock_usage = MagicMock()
    mock_usage.request_tokens = 10
    mock_usage.response_tokens = 20
    mock_usage.total_tokens = 30
    mock_result.usage = MagicMock(return_value=mock_usage)

    mock_agent.run = AsyncMock(return_value=mock_result)

    # Mock run_stream() method for streaming chat
    async def mock_stream_generator():
        """Mock streaming response generator."""
        # Yield some mock chunks
        for chunk in ["This ", "is ", "a ", "mock ", "response."]:
            yield chunk

    mock_stream_context = MagicMock()
    mock_stream_context.__aenter__ = AsyncMock(return_value=mock_stream_context)
    mock_stream_context.__aexit__ = AsyncMock(return_value=None)

    async def mock_stream_text(delta=True, debounce_by=0.01):
        async for chunk in mock_stream_generator():
            yield chunk

    mock_stream_context.stream_text = mock_stream_text

    # usage() should return a simple object with attributes
    mock_usage = MagicMock()
    mock_usage.request_tokens = 10
    mock_usage.response_tokens = 20
    mock_usage.total_tokens = 30
    mock_stream_context.usage = MagicMock(return_value=mock_usage)

    mock_agent.run_stream.return_value = mock_stream_context

    return mock_agent


@pytest.fixture
def client(mock_db):
    """Create a test client for the FastAPI application."""
    # Import TokenUsage to patch its aggregate method
    from models.chat import TokenUsage

    # Mock the database init/close and notification services
    with (
        patch("main.init_db", new_callable=AsyncMock),
        patch("main.close_db", new_callable=AsyncMock),
        patch("main.init_meilisearch", mock_init_meilisearch),
        # Patch where get_meilisearch_client is USED, not where it's defined
        patch(
            "services.search.service.get_meilisearch_client",
            mock_get_meilisearch_client,
        ),
        # Patch where get_chat_agent is USED, not where it's defined
        patch("services.chat.service.get_chat_agent", mock_get_chat_agent),
        patch("services.email.send_magic_link_email", mock_send_email),
        patch("services.admin_notify.telegram", mock_admin_notify_telegram),
        patch("services.admin_notify.email", mock_admin_notify_email),
        # Mock settings to ensure tests work regardless of environment variables
        patch("routers.chat.settings.openai_api_key", None),
        # Mock TokenUsage.aggregate since mongomock doesn't support $sum operator
        patch.object(TokenUsage, "aggregate", mock_token_usage_aggregate),
    ):
        # Reset rate limiter storage to prevent test interference
        from core.rate_limiting import limiter
        from main import app

        limiter.reset()

        # Add test-only routes for edge case testing
        @app.get("/test/not-found")
        def test_not_found():
            raise HTTPException(status_code=404, detail="Not found")

        @app.get("/test/server-error")
        def test_server_error():
            raise HTTPException(status_code=500, detail="Internal server error")

        with TestClient(app, raise_server_exceptions=False) as test_client:
            yield test_client
