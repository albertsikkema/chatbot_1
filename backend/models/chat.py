"""MongoDB chat models using Beanie ODM."""

from datetime import UTC, datetime
from enum import Enum
from typing import Annotated

from beanie import Document, Indexed
from pydantic import BaseModel, Field


class SessionStatus(str, Enum):
    ACTIVE = "active"
    ARCHIVED = "archived"


class MessageRole(str, Enum):
    USER = "user"
    ASSISTANT = "assistant"
    SYSTEM = "system"


class ChatMessage(BaseModel):
    """Individual message within a chat session (embedded document)."""

    role: MessageRole
    content: str
    created_at: datetime = Field(default_factory=lambda: datetime.now(UTC))

    # For streaming - marks if assistant response is complete
    is_complete: bool = True


class ChatSession(Document):
    """Chat session linked to a user."""

    user_id: Annotated[str, Indexed()]  # MongoDB ObjectId as string

    title: str | None = None
    model: str = "gpt-5.2"
    system_prompt: str | None = None
    status: SessionStatus = SessionStatus.ACTIVE

    # Embedded messages for fast retrieval
    messages: list[ChatMessage] = Field(default_factory=list)

    # Conversation summarization for long sessions
    # Research-backed approach: summarize old messages, keep recent ones verbatim
    # Example with 31 messages (trigger=20, keep_recent=10):
    #   - messages[0:21] summarized into conversation_summary
    #   - messages[21:31] kept verbatim (last 10)
    #   - LLM receives: [summary] + [messages 21-31]
    conversation_summary: str | None = None  # LLM-generated summary of old messages
    messages_summarized_count: int = 0  # How many messages from start are summarized

    created_at: datetime = Field(default_factory=lambda: datetime.now(UTC))
    updated_at: datetime = Field(default_factory=lambda: datetime.now(UTC))
    # Initialize to created_at to avoid null sorting issues in MongoDB
    last_message_at: datetime = Field(default_factory=lambda: datetime.now(UTC))

    class Settings:
        name = "chat_sessions"
        indexes = [
            [("user_id", 1), ("status", 1)],
            [("user_id", 1), ("last_message_at", -1)],
        ]


class TokenUsage(Document):
    """Track token usage per request for cost analysis."""

    user_id: Annotated[str, Indexed()]
    session_id: str  # Reference to ChatSession

    model: str
    prompt_tokens: int = 0
    completion_tokens: int = 0

    created_at: datetime = Field(default_factory=lambda: datetime.now(UTC))

    class Settings:
        name = "token_usage"
        indexes = [
            [("user_id", 1), ("created_at", -1)],
        ]

    @property
    def total_tokens(self) -> int:
        return self.prompt_tokens + self.completion_tokens
