"""Chat API endpoints with streaming support."""

import json
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from fastapi.responses import StreamingResponse
from loguru import logger
from pydantic import BaseModel, Field, field_validator

from auth.dependencies import get_current_user
from core.config import settings
from core.rate_limiting import limiter
from models.user import User
from services.chat import ChatService, get_chat_service

router = APIRouter(prefix="/chat", tags=["chat"])


class ChatRequest(BaseModel):
    prompt: str = Field(..., min_length=1, max_length=10000)
    session_id: str | None = Field(None, pattern=r"^[a-f0-9]{24}$")

    @field_validator("prompt")
    @classmethod
    def validate_prompt(cls, v: str) -> str:
        """Strip whitespace and validate prompt is not empty."""
        v = v.strip()
        if not v:
            raise ValueError("Prompt cannot be empty or whitespace")
        return v


class ChatResponse(BaseModel):
    response: str
    session_id: str
    usage: dict


class SessionResponse(BaseModel):
    id: str
    title: str | None
    model: str
    message_count: int
    created_at: str
    last_message_at: str | None


@router.post("/stream")
@limiter.limit("30/minute")
async def chat_stream(
    request: Request,
    response: Response,
    body: ChatRequest,
    current_user: Annotated[User, Depends(get_current_user)],
    service: Annotated[ChatService, Depends(get_chat_service)],
) -> StreamingResponse:
    """Stream a chat response using Server-Sent Events."""
    # Validate OpenAI API key is configured before starting stream
    if not settings.openai_api_key:
        logger.error("Chat stream attempted but OpenAI API key not configured")
        raise HTTPException(
            status_code=503,
            detail="Service temporarily unavailable",
        )

    async def generate():
        try:
            async for chunk in service.chat_stream(
                user_id=str(current_user.id),
                prompt=body.prompt,
                session_id=body.session_id,
            ):
                yield f"data: {json.dumps(chunk)}\n\n"
        except ValueError as e:
            # Client error - expected scenario (invalid session, etc.)
            logger.warning(
                f"Chat stream validation error for user {current_user.id}: {e}"
            )
            yield f"data: {json.dumps({'error': str(e)})}\n\n"
        except Exception as e:
            # Unexpected error - log for debugging
            logger.error(
                f"Chat stream unexpected error for user {current_user.id}: {e}",
                exc_info=True,
            )
            yield f"data: {json.dumps({'error': 'An unexpected error occurred'})}\n\n"

    return StreamingResponse(
        generate(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )


@router.post("", response_model=ChatResponse)
@limiter.limit("30/minute")
async def chat_complete(
    request: Request,
    response: Response,
    body: ChatRequest,
    current_user: Annotated[User, Depends(get_current_user)],
    service: Annotated[ChatService, Depends(get_chat_service)],
) -> ChatResponse:
    """Non-streaming chat endpoint."""
    # Validate OpenAI API key is configured
    if not settings.openai_api_key:
        logger.error("Chat complete attempted but OpenAI API key not configured")
        raise HTTPException(
            status_code=503,
            detail="Service temporarily unavailable",
        )

    try:
        response_text, session_id, usage = await service.chat_complete(
            user_id=str(current_user.id),
            prompt=body.prompt,
            session_id=body.session_id,
        )
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e)) from None

    return ChatResponse(
        response=response_text,
        session_id=session_id,
        usage=usage,
    )


@router.get("/sessions", response_model=list[SessionResponse])
async def list_sessions(
    current_user: Annotated[User, Depends(get_current_user)],
    service: Annotated[ChatService, Depends(get_chat_service)],
    limit: int = 50,
    offset: int = 0,
) -> list[SessionResponse]:
    """List user's chat sessions."""
    sessions = await service.list_sessions(
        user_id=str(current_user.id),
        limit=limit,
        offset=offset,
    )
    return [
        SessionResponse(
            id=str(s.id),
            title=s.title,
            model=s.model,
            message_count=len(s.messages),
            created_at=s.created_at.isoformat(),
            last_message_at=s.last_message_at.isoformat()
            if s.last_message_at
            else None,
        )
        for s in sessions
    ]


@router.get("/sessions/{session_id}")
async def get_session(
    session_id: str,
    current_user: Annotated[User, Depends(get_current_user)],
    service: Annotated[ChatService, Depends(get_chat_service)],
):
    """Get a specific session with messages."""
    session = await service.get_session(
        session_id=session_id,
        user_id=str(current_user.id),
    )
    if not session:
        raise HTTPException(status_code=404, detail="Session not found")

    return {
        "id": str(session.id),
        "title": session.title,
        "model": session.model,
        "created_at": session.created_at.isoformat(),
        "messages": [
            {
                "role": m.role.value,
                "content": m.content,
                "created_at": m.created_at.isoformat(),
            }
            for m in session.messages
        ],
    }


@router.delete("/sessions/{session_id}")
async def archive_session(
    session_id: str,
    current_user: Annotated[User, Depends(get_current_user)],
    service: Annotated[ChatService, Depends(get_chat_service)],
):
    """Archive a chat session."""
    if not await service.archive_session(session_id, str(current_user.id)):
        raise HTTPException(status_code=404, detail="Session not found")
    return {"status": "archived"}


@router.get("/usage")
async def get_usage_stats(
    current_user: Annotated[User, Depends(get_current_user)],
    service: Annotated[ChatService, Depends(get_chat_service)],
):
    """Get token usage statistics for current user."""
    return await service.get_user_usage_summary(str(current_user.id))
