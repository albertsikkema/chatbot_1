"""Chat service with streaming and MongoDB storage."""

from collections.abc import AsyncIterator
from datetime import UTC, datetime

from bson import ObjectId
from loguru import logger
from pydantic_ai.messages import (
    ModelMessage,
    ModelRequest,
    ModelResponse,
    SystemPromptPart,
    TextPart,
    UserPromptPart,
)

from core.config import settings
from models.chat import (
    ChatMessage,
    ChatSession,
    MessageRole,
    SessionStatus,
    TokenUsage,
)
from services.chat.agent import ChatDeps, get_chat_agent


class ChatService:
    """Service for managing AI chat conversations."""

    def __init__(self, agent=None):
        """Initialize chat service.

        Args:
            agent: Optional PydanticAI agent for testing. If None, uses get_chat_agent()
        """
        self._agent = agent

    def _get_agent(self):
        """Get the chat agent (allows dependency injection for testing)."""
        return self._agent if self._agent is not None else get_chat_agent()

    @staticmethod
    def should_summarize(
        total_messages: int,
        messages_summarized: int,
        trigger_threshold: int,
        keep_recent: int,
    ) -> tuple[bool, int]:
        """Determine if summarization is needed and how many messages to summarize.

        Pure function - easy to test without dependencies.

        Args:
            total_messages: Total number of messages in session
            messages_summarized: Number of messages already summarized
            trigger_threshold: Minimum messages before summarization starts
            keep_recent: Number of recent messages to keep verbatim

        Returns:
            Tuple of (should_summarize, messages_to_summarize_up_to)
        """
        # Don't summarize if below threshold
        if total_messages <= trigger_threshold:
            return False, 0

        # Calculate how many messages should be in the summary
        messages_to_summarize_up_to = total_messages - keep_recent

        # Check if we need to update the summary
        if messages_summarized >= messages_to_summarize_up_to:
            # Already up to date
            return False, 0

        return True, messages_to_summarize_up_to

    async def create_session(
        self,
        user_id: str,
        model: str | None = None,
        title: str | None = None,
        system_prompt: str | None = None,
    ) -> ChatSession:
        """Create a new chat session."""
        session = ChatSession(
            user_id=user_id,
            model=model or settings.openai_model,
            title=title,
            system_prompt=system_prompt,
        )
        await session.insert()
        logger.info(f"Created chat session {session.id} for user {user_id}")
        return session

    async def get_session(
        self,
        session_id: str,
        user_id: str,
    ) -> ChatSession | None:
        """Get a session by ID, verifying ownership."""
        return await ChatSession.find_one(
            ChatSession.id == ObjectId(session_id),
            ChatSession.user_id == user_id,
            ChatSession.status != SessionStatus.ARCHIVED,
        )

    async def list_sessions(
        self,
        user_id: str,
        limit: int = 50,
        offset: int = 0,
    ) -> list[ChatSession]:
        """List user's active chat sessions."""
        return (
            await ChatSession.find(
                ChatSession.user_id == user_id,
                ChatSession.status == SessionStatus.ACTIVE,
            )
            .sort(-ChatSession.last_message_at)
            .skip(offset)
            .limit(limit)
            .to_list()
        )

    async def archive_session(self, session_id: str, user_id: str) -> bool:
        """Archive a session. Returns True if found and archived."""
        result = await ChatSession.find_one(
            ChatSession.id == ObjectId(session_id),
            ChatSession.user_id == user_id,
        )
        if result:
            result.status = SessionStatus.ARCHIVED
            result.updated_at = datetime.now(UTC)
            await result.save()
            return True
        return False

    def _messages_to_pydantic_ai(
        self, messages: list[ChatMessage]
    ) -> list[ModelMessage]:
        """Convert database messages to PydanticAI format."""
        pydantic_messages: list[ModelMessage] = []
        for msg in messages:
            if msg.role == MessageRole.USER:
                # User messages become ModelRequest with UserPromptPart
                pydantic_messages.append(
                    ModelRequest(
                        parts=[UserPromptPart(content=msg.content)],
                        timestamp=msg.created_at,
                    )
                )
            elif msg.role == MessageRole.ASSISTANT:
                # Assistant messages become ModelResponse with TextPart
                pydantic_messages.append(
                    ModelResponse(
                        parts=[TextPart(content=msg.content)],
                        timestamp=msg.created_at,
                        # Usage defaults to Usage() via default_factory
                        # Other required fields have sensible defaults from PydanticAI
                    )
                )
        return pydantic_messages

    async def _summarize_messages(
        self, messages: list[ChatMessage], existing_summary: str | None = None
    ) -> str:
        """Summarize a list of messages into a concise summary.

        This method calls the LLM to generate a natural language summary of the
        conversation. Summaries are incremental - new summaries append to existing
        ones to maintain full conversation context.

        Example flow:
        - First call (messages 1-11): Creates initial summary
        - Second call (messages 12-21): Appends to existing summary
        - Result: Comprehensive summary of messages 1-21

        Args:
            messages: Messages to summarize
            existing_summary: If provided, append new summary to this (incremental)

        Returns:
            Condensed summary of the conversation (up to 1000 words)
        """
        # Format messages for summarization
        conversation_text = "\n".join(
            [f"{msg.role.value.upper()}: {msg.content}" for msg in messages]
        )

        # Build summarization prompt
        if existing_summary:
            prompt = f"""Previous conversation summary:
{existing_summary}

Continue the summary with these new messages:
{conversation_text}

Provide a concise, comprehensive summary that captures key points, decisions, and context. Keep it under 1000 words."""
        else:
            prompt = f"""Summarize this conversation concisely, capturing key points, decisions, and important context. Keep it under 1000 words:

{conversation_text}"""

        # Call LLM to generate summary
        result = await self._get_agent().run(
            prompt,
            message_history=[],  # No history for summarization
            deps=ChatDeps(user_id="system", session_id="summarization"),
        )

        logger.info(
            f"Summarized {len(messages)} messages "
            f"({'appending to existing' if existing_summary else 'new summary'})"
        )

        return result.output

    async def _maybe_summarize_session(self, session: ChatSession) -> None:
        """Check if session needs summarization and perform it if needed.

        Research-backed thresholds:
        - Trigger at 20+ messages (industry standard)
        - Keep last 10 messages verbatim (optimal recency window)

        How it works:
        1. Check if total messages > trigger (20)
        2. Calculate which messages need summarization (all except last 10)
        3. Only summarize NEW messages (incremental, not from scratch)
        4. Save summary to DB for reuse

        Example with 31 messages:
        - Total: 31, Trigger: 20, Keep: 10
        - Need to summarize up to: 31 - 10 = 21
        - Already summarized: 11 (from previous turn at message 21)
        - NEW messages to summarize: messages[11:21] (only 10 new ones!)
        - Result: Append summary of 12-21 to existing summary of 1-11
        - Final: messages_summarized_count = 21

        Performance:
        - Summarization happens ONCE per batch (cached in DB)
        - No re-summarization of old messages
        - Subsequent requests just read from DB (fast!)
        """
        total_messages = len(session.messages)
        trigger_threshold = settings.chat_summarization_trigger
        keep_recent = settings.chat_recent_messages_keep

        # Use pure function to decide if summarization is needed
        should_summarize, messages_to_summarize_up_to = self.should_summarize(
            total_messages=total_messages,
            messages_summarized=session.messages_summarized_count,
            trigger_threshold=trigger_threshold,
            keep_recent=keep_recent,
        )

        if not should_summarize:
            return

        # Get ONLY the NEW messages that need summarization (incremental)
        # Example: messages[11:21] if we already summarized 0-11
        messages_to_summarize = session.messages[
            session.messages_summarized_count : messages_to_summarize_up_to
        ]

        if not messages_to_summarize:
            return

        # Generate summary (append to existing if present - incremental approach)
        session.conversation_summary = await self._summarize_messages(
            messages_to_summarize, session.conversation_summary
        )
        session.messages_summarized_count = messages_to_summarize_up_to
        session.updated_at = datetime.now(UTC)

        # Save session with updated summary
        await session.save()
        logger.info(
            f"Session {session.id}: Updated summary "
            f"(summarized {session.messages_summarized_count}/{total_messages} messages)"
        )

    def _prepare_message_history(self, session: ChatSession) -> list[ModelMessage]:
        """Prepare message history with summarization support.

        This method determines what context to send to the LLM:
        - WITH summary: [summary] + [recent unsummarized messages]
        - WITHOUT summary: [all messages]

        Example with 31 messages (21 summarized, 10 recent):
        - Summary covers messages 0-20
        - Recent messages: 21-30 (verbatim)
        - Sent to LLM: [summary of 0-20] + [messages 21-30]

        Token efficiency:
        - All 31 messages: ~6,200 tokens
        - Summary + 10 recent: ~1,800 tokens (70% reduction)

        Returns:
            List of messages in PydanticAI format ready for LLM
        """
        if not session.messages:
            return []

        # Use summarization if available
        if session.conversation_summary and session.messages_summarized_count > 0:
            # Get recent messages (not yet summarized)
            # Example: messages[21:31] if messages_summarized_count = 21
            recent_messages = session.messages[session.messages_summarized_count :]

            # Build history with summary prepended as a system message
            # The LLM sees the summary first, then recent detailed messages
            history: list[ModelMessage] = [
                ModelRequest(
                    parts=[
                        SystemPromptPart(
                            content=f"Previous conversation summary:\n{session.conversation_summary}"
                        )
                    ],
                    timestamp=datetime.now(UTC),
                )
            ]

            # Add recent messages (verbatim for rich detail)
            if recent_messages:
                history.extend(self._messages_to_pydantic_ai(recent_messages))

            return history

        # No summarization yet - return all messages
        # This happens when total messages <= trigger threshold (20)
        return self._messages_to_pydantic_ai(session.messages)

    async def chat_stream(
        self,
        user_id: str,
        prompt: str,
        session_id: str | None = None,
    ) -> AsyncIterator[dict]:
        """Stream a chat response, storing conversation in MongoDB.

        Yields JSON-serializable dicts:
        - {"session_id": "..."} - First chunk with session ID
        - {"content": "..."} - Text content chunks
        - {"done": true, "usage": {...}} - Final chunk with usage stats

        Automatic summarization flow:
        1. Load session from DB
        2. Check if summarization needed (messages > 20)
        3. If needed: Summarize old messages, save to DB
        4. Prepare context: [summary] + [recent messages]
        5. Stream LLM response with optimized context
        6. Save response to session

        The user doesn't see summarization happening - it's transparent.
        """
        # Get or create session
        if session_id:
            session = await self.get_session(session_id, user_id)
            if not session:
                raise ValueError(f"Session {session_id} not found")
        else:
            session = await self.create_session(user_id)

        # Yield session ID first so client can track it
        yield {"session_id": str(session.id)}

        # Check if summarization is needed and perform it
        # This is where the magic happens - old messages get compressed
        # Example: At message 21, summarize messages 1-11, keep 12-21 verbatim
        await self._maybe_summarize_session(session)

        # Prepare message history (with summarization if available)
        # This builds the optimized context sent to the LLM
        history = self._prepare_message_history(session)

        # Add user message
        user_message = ChatMessage(role=MessageRole.USER, content=prompt)
        session.messages.append(user_message)
        session.last_message_at = datetime.now(UTC)
        session.updated_at = datetime.now(UTC)

        # Create dependencies
        deps = ChatDeps(user_id=user_id, session_id=str(session.id))

        # Stream response
        collected_content: list[str] = []

        try:
            async with self._get_agent().run_stream(
                prompt,
                message_history=history,
                deps=deps,
            ) as result:
                async for text in result.stream_text(delta=True, debounce_by=0.01):
                    collected_content.append(text)
                    yield {"content": text}

                # Get usage stats
                usage = result.usage()

            # Save assistant message
            full_response = "".join(collected_content)
            assistant_message = ChatMessage(
                role=MessageRole.ASSISTANT,
                content=full_response,
            )
            session.messages.append(assistant_message)
            await session.save()

            # Record token usage
            await self._record_usage(
                user_id=user_id,
                session_id=str(session.id),
                usage=usage,
            )

            # Yield final chunk with usage stats
            yield {
                "done": True,
                "usage": {
                    "prompt_tokens": usage.input_tokens or 0,
                    "completion_tokens": usage.output_tokens or 0,
                    "total_tokens": usage.total_tokens or 0,
                },
            }

        except Exception as e:
            logger.error(f"Chat stream error: {e}")
            raise

    async def chat_complete(
        self,
        user_id: str,
        prompt: str,
        session_id: str | None = None,
    ) -> tuple[str, str, dict]:
        """Non-streaming chat. Returns (response, session_id, usage).

        Automatic summarization flow (same as streaming):
        1. Load session from DB
        2. Check if summarization needed (messages > 20)
        3. If needed: Summarize old messages, save to DB
        4. Prepare context: [summary] + [recent messages]
        5. Get LLM response with optimized context
        6. Save response and token usage to session
        """
        if session_id:
            session = await self.get_session(session_id, user_id)
            if not session:
                raise ValueError(f"Session {session_id} not found")
        else:
            session = await self.create_session(user_id)

        # Check if summarization is needed and perform it
        # Identical logic to streaming - keeps context optimized
        await self._maybe_summarize_session(session)

        # Prepare message history (with summarization if available)
        # Builds the same optimized context as streaming
        history = self._prepare_message_history(session)

        # Add user message
        session.messages.append(ChatMessage(role=MessageRole.USER, content=prompt))
        session.last_message_at = datetime.now(UTC)

        deps = ChatDeps(user_id=user_id, session_id=str(session.id))

        # Run agent
        result = await self._get_agent().run(prompt, message_history=history, deps=deps)

        # Save assistant message
        session.messages.append(
            ChatMessage(
                role=MessageRole.ASSISTANT,
                content=result.output,
            )
        )
        await session.save()

        # Record usage
        usage = result.usage()
        await self._record_usage(user_id, str(session.id), usage)

        return (
            result.output,
            str(session.id),
            {
                "input_tokens": usage.input_tokens or 0,
                "output_tokens": usage.output_tokens or 0,
                "total_tokens": usage.total_tokens or 0,
            },
        )

    async def _record_usage(
        self,
        user_id: str,
        session_id: str,
        usage,
    ) -> TokenUsage:
        """Record token usage for a request."""
        token_usage = TokenUsage(
            user_id=user_id,
            session_id=session_id,
            model=settings.openai_model,
            prompt_tokens=usage.input_tokens or 0,
            completion_tokens=usage.output_tokens or 0,
        )
        await token_usage.insert()
        return token_usage

    async def get_user_usage_summary(self, user_id: str) -> dict:
        """Get aggregated token usage for a user."""
        pipeline = [
            {"$match": {"user_id": user_id}},
            {
                "$group": {
                    "_id": None,
                    "total_prompt": {"$sum": "$prompt_tokens"},
                    "total_completion": {"$sum": "$completion_tokens"},
                    "request_count": {"$sum": 1},
                }
            },
        ]
        results = await TokenUsage.aggregate(pipeline).to_list()

        if not results:
            return {
                "prompt_tokens": 0,
                "completion_tokens": 0,
                "total_tokens": 0,
                "request_count": 0,
            }

        r = results[0]
        return {
            "prompt_tokens": r["total_prompt"],
            "completion_tokens": r["total_completion"],
            "total_tokens": r["total_prompt"] + r["total_completion"],
            "request_count": r["request_count"],
        }
