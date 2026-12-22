"""Unit tests for chat service."""

from datetime import UTC, datetime
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from bson import ObjectId

from models.chat import ChatMessage, ChatSession, MessageRole, SessionStatus
from services.chat.service import ChatService


def test_service_initializes():
    """Test that service initializes correctly."""
    service = ChatService()
    assert service is not None


def test_sanitize_filter_value():
    """Test filter value sanitization for search service consistency."""
    # This is actually on SearchService, but adding coverage
    from services.search.service import SearchService

    result = SearchService._sanitize_filter_value("user's input")
    assert result == "user''s input"


@pytest.mark.asyncio
async def test_archive_session():
    """Test archiving a session."""
    service = ChatService()

    # Mock the session
    mock_session = MagicMock(spec=ChatSession)
    mock_session.id = ObjectId()
    mock_session.status = SessionStatus.ACTIVE
    mock_session.updated_at = datetime.now(UTC)
    mock_session.save = AsyncMock()

    with patch.object(ChatSession, "find_one", new_callable=AsyncMock) as mock_find:
        mock_find.return_value = mock_session

        result = await service.archive_session(str(mock_session.id), "user123")

        assert result is True
        assert mock_session.status == SessionStatus.ARCHIVED
        mock_session.save.assert_called_once()


@pytest.mark.asyncio
async def test_archive_session_not_found():
    """Test archiving a non-existent session."""
    service = ChatService()

    with patch.object(ChatSession, "find_one", new_callable=AsyncMock) as mock_find:
        mock_find.return_value = None

        result = await service.archive_session("507f1f77bcf86cd799439011", "user123")

        assert result is False


def test_should_summarize_below_threshold():
    """Test summarization decision when below threshold."""
    should, count = ChatService.should_summarize(
        total_messages=15,
        messages_summarized=0,
        trigger_threshold=20,
        keep_recent=10,
    )
    assert should is False
    assert count == 0


def test_should_summarize_at_threshold():
    """Test summarization decision at exactly threshold."""
    should, count = ChatService.should_summarize(
        total_messages=20,
        messages_summarized=0,
        trigger_threshold=20,
        keep_recent=10,
    )
    assert should is False
    assert count == 0


def test_should_summarize_above_threshold():
    """Test summarization decision above threshold."""
    should, count = ChatService.should_summarize(
        total_messages=25,
        messages_summarized=0,
        trigger_threshold=20,
        keep_recent=10,
    )
    assert should is True
    assert count == 15  # 25 - 10 = 15 messages to summarize


def test_should_summarize_already_summarized():
    """Test summarization decision when already up to date."""
    should, count = ChatService.should_summarize(
        total_messages=25,
        messages_summarized=15,  # Already summarized up to here
        trigger_threshold=20,
        keep_recent=10,
    )
    assert should is False
    assert count == 0


def test_should_summarize_incremental():
    """Test incremental summarization with new messages."""
    # Previously summarized 11 messages, now have 31 total
    should, count = ChatService.should_summarize(
        total_messages=31,
        messages_summarized=11,
        trigger_threshold=20,
        keep_recent=10,
    )
    assert should is True
    assert count == 21  # 31 - 10 = 21 (need to summarize 10 more)


def test_dependency_injection():
    """Test that agent can be injected for testing."""
    mock_agent = MagicMock()
    service = ChatService(agent=mock_agent)

    # Should return the injected agent
    assert service._get_agent() == mock_agent


def test_default_agent():
    """Test that default agent is used when none injected."""
    service = ChatService()

    with patch("services.chat.service.get_chat_agent") as mock_get:
        mock_agent = MagicMock()
        mock_get.return_value = mock_agent

        assert service._get_agent() == mock_agent
        mock_get.assert_called_once()


@pytest.mark.asyncio
async def test_summarize_messages_with_injected_agent():
    """Test message summarization with injected mock agent."""
    mock_agent = MagicMock()
    mock_result = MagicMock()
    mock_result.output = "This is a test summary"
    mock_agent.run = AsyncMock(return_value=mock_result)

    service = ChatService(agent=mock_agent)

    messages = [
        ChatMessage(role=MessageRole.USER, content="Hello"),
        ChatMessage(role=MessageRole.ASSISTANT, content="Hi there"),
    ]

    result = await service._summarize_messages(messages)

    assert result == "This is a test summary"
    mock_agent.run.assert_called_once()


class TestMessagesToPydanticAI:
    """Tests for _messages_to_pydantic_ai conversion."""

    def test_empty_messages(self):
        """Empty list returns empty list."""
        service = ChatService()
        result = service._messages_to_pydantic_ai([])
        assert result == []

    def test_user_message_conversion(self):
        """User message converts to ModelRequest with UserPromptPart."""
        from pydantic_ai.messages import ModelRequest, UserPromptPart

        service = ChatService()
        messages = [
            ChatMessage(
                role=MessageRole.USER,
                content="Hello, how are you?",
                created_at=datetime(2024, 1, 15, 10, 30, tzinfo=UTC),
            )
        ]

        result = service._messages_to_pydantic_ai(messages)

        assert len(result) == 1
        assert isinstance(result[0], ModelRequest)
        assert len(result[0].parts) == 1
        assert isinstance(result[0].parts[0], UserPromptPart)
        assert result[0].parts[0].content == "Hello, how are you?"
        assert result[0].timestamp == datetime(2024, 1, 15, 10, 30, tzinfo=UTC)

    def test_assistant_message_conversion(self):
        """Assistant message converts to ModelResponse with TextPart."""
        from pydantic_ai.messages import ModelResponse, TextPart

        service = ChatService()
        messages = [
            ChatMessage(
                role=MessageRole.ASSISTANT,
                content="I'm doing well, thank you!",
                created_at=datetime(2024, 1, 15, 10, 31, tzinfo=UTC),
            )
        ]

        result = service._messages_to_pydantic_ai(messages)

        assert len(result) == 1
        assert isinstance(result[0], ModelResponse)
        assert len(result[0].parts) == 1
        assert isinstance(result[0].parts[0], TextPart)
        assert result[0].parts[0].content == "I'm doing well, thank you!"
        assert result[0].timestamp == datetime(2024, 1, 15, 10, 31, tzinfo=UTC)

    def test_mixed_conversation(self):
        """Multiple messages convert in order."""
        from pydantic_ai.messages import ModelRequest, ModelResponse

        service = ChatService()
        messages = [
            ChatMessage(role=MessageRole.USER, content="Question 1"),
            ChatMessage(role=MessageRole.ASSISTANT, content="Answer 1"),
            ChatMessage(role=MessageRole.USER, content="Question 2"),
            ChatMessage(role=MessageRole.ASSISTANT, content="Answer 2"),
        ]

        result = service._messages_to_pydantic_ai(messages)

        assert len(result) == 4
        assert isinstance(result[0], ModelRequest)
        assert isinstance(result[1], ModelResponse)
        assert isinstance(result[2], ModelRequest)
        assert isinstance(result[3], ModelResponse)


class TestPrepareMessageHistory:
    """Tests for _prepare_message_history with summarization support."""

    def test_empty_session(self):
        """Empty session returns empty history."""
        service = ChatService()
        session = MagicMock(spec=ChatSession)
        session.messages = []
        session.conversation_summary = None
        session.messages_summarized_count = 0

        result = service._prepare_message_history(session)

        assert result == []

    def test_no_summarization_returns_all_messages(self):
        """Without summary, all messages are converted."""
        from pydantic_ai.messages import ModelRequest, ModelResponse

        service = ChatService()
        session = MagicMock(spec=ChatSession)
        session.messages = [
            ChatMessage(role=MessageRole.USER, content="Hello"),
            ChatMessage(role=MessageRole.ASSISTANT, content="Hi"),
        ]
        session.conversation_summary = None
        session.messages_summarized_count = 0

        result = service._prepare_message_history(session)

        assert len(result) == 2
        assert isinstance(result[0], ModelRequest)
        assert isinstance(result[1], ModelResponse)

    def test_with_summary_prepends_system_message(self):
        """With summary, prepends system prompt with summary."""
        from pydantic_ai.messages import ModelRequest, SystemPromptPart

        service = ChatService()
        session = MagicMock(spec=ChatSession)
        session.messages = [
            ChatMessage(role=MessageRole.USER, content="Old message 1"),
            ChatMessage(role=MessageRole.ASSISTANT, content="Old response 1"),
            ChatMessage(role=MessageRole.USER, content="Recent message"),
            ChatMessage(role=MessageRole.ASSISTANT, content="Recent response"),
        ]
        session.conversation_summary = "The user asked about X and I explained Y."
        session.messages_summarized_count = 2  # First 2 messages summarized

        result = service._prepare_message_history(session)

        # Should have: 1 system prompt + 2 recent messages
        assert len(result) == 3

        # First should be system prompt with summary
        assert isinstance(result[0], ModelRequest)
        assert len(result[0].parts) == 1
        assert isinstance(result[0].parts[0], SystemPromptPart)
        assert "Previous conversation summary:" in result[0].parts[0].content
        assert "The user asked about X and I explained Y." in result[0].parts[0].content

    def test_with_summary_includes_recent_messages(self):
        """With summary, includes recent unsummarized messages."""
        from pydantic_ai.messages import ModelRequest, ModelResponse

        service = ChatService()
        session = MagicMock(spec=ChatSession)
        # 4 total messages, 2 summarized
        session.messages = [
            ChatMessage(role=MessageRole.USER, content="Summarized 1"),
            ChatMessage(role=MessageRole.ASSISTANT, content="Summarized 2"),
            ChatMessage(role=MessageRole.USER, content="Recent question"),
            ChatMessage(role=MessageRole.ASSISTANT, content="Recent answer"),
        ]
        session.conversation_summary = "Earlier discussion about topic X."
        session.messages_summarized_count = 2

        result = service._prepare_message_history(session)

        # 1 system (summary) + 2 recent = 3
        assert len(result) == 3

        # Recent messages should be the last 2
        assert isinstance(result[1], ModelRequest)
        assert result[1].parts[0].content == "Recent question"
        assert isinstance(result[2], ModelResponse)
        assert result[2].parts[0].content == "Recent answer"

    def test_summary_with_no_recent_messages(self):
        """Summary exists but all messages are summarized (edge case)."""
        from pydantic_ai.messages import ModelRequest, SystemPromptPart

        service = ChatService()
        session = MagicMock(spec=ChatSession)
        session.messages = [
            ChatMessage(role=MessageRole.USER, content="Old"),
            ChatMessage(role=MessageRole.ASSISTANT, content="Old reply"),
        ]
        session.conversation_summary = "Complete conversation summary."
        session.messages_summarized_count = 2  # All messages summarized

        result = service._prepare_message_history(session)

        # Should just have the summary system prompt
        assert len(result) == 1
        assert isinstance(result[0], ModelRequest)
        assert isinstance(result[0].parts[0], SystemPromptPart)


class TestTokenUsageWithRealAgent:
    """Token counts flow from a real pydantic-ai run into the response and DB.

    Uses pydantic-ai's TestModel (no network) so a rename in the usage API,
    or use of a deprecated call form, fails here instead of being hidden by
    MagicMock attributes. pydantic-ai's own deprecation warning subclasses
    UserWarning, so both categories are turned into errors.
    """

    pytestmark = [
        pytest.mark.filterwarnings("error::DeprecationWarning"),
        pytest.mark.filterwarnings("error::UserWarning"),
    ]

    @pytest.fixture
    def service(self):
        from pydantic_ai import Agent
        from pydantic_ai.models.test import TestModel

        from services.chat.agent import ChatDeps

        agent = Agent(TestModel(custom_output_text="pong"), deps_type=ChatDeps)
        return ChatService(agent=agent)

    async def test_chat_complete_records_usage(self, mock_db, service):
        from models.chat import TokenUsage

        output, session_id, usage = await service.chat_complete("user-1", "ping")

        assert output == "pong"
        assert usage["input_tokens"] > 0
        assert usage["output_tokens"] > 0
        assert usage["total_tokens"] == usage["input_tokens"] + usage["output_tokens"]
        recorded = await TokenUsage.find_one(TokenUsage.session_id == session_id)
        assert recorded.prompt_tokens == usage["input_tokens"]
        assert recorded.completion_tokens == usage["output_tokens"]

    async def test_chat_stream_records_usage(self, mock_db, service):
        from models.chat import TokenUsage

        chunks = [chunk async for chunk in service.chat_stream("user-1", "ping")]

        session_id = chunks[0]["session_id"]
        text = "".join(c["content"] for c in chunks if "content" in c)
        usage = chunks[-1]["usage"]
        assert text == "pong"
        assert chunks[-1]["done"] is True
        assert usage["prompt_tokens"] > 0
        assert usage["completion_tokens"] > 0
        assert (
            usage["total_tokens"] == usage["prompt_tokens"] + usage["completion_tokens"]
        )
        recorded = await TokenUsage.find_one(TokenUsage.session_id == session_id)
        assert recorded.prompt_tokens == usage["prompt_tokens"]
        assert recorded.completion_tokens == usage["completion_tokens"]
