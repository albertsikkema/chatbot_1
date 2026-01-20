"""Chat service using PydanticAI with MongoDB storage."""

from services.chat.service import ChatService


def get_chat_service() -> ChatService:
    """Dependency for chat service."""
    return ChatService()


__all__ = ["ChatService", "get_chat_service"]
