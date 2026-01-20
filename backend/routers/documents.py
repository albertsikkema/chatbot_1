"""Document API endpoints for RAG."""

from typing import Annotated

import meilisearch
from fastapi import APIRouter, Depends, HTTPException, Request, Response
from loguru import logger
from pydantic import BaseModel, Field, field_validator

from auth.dependencies import get_current_user
from core.rate_limiting import limiter
from models.user import User
from services.search import SearchService, get_search_service

router = APIRouter(prefix="/documents", tags=["documents"])


class DocumentCreate(BaseModel):
    title: str = Field(..., min_length=1, max_length=500)
    content: str = Field(..., min_length=1, max_length=1_000_000)  # 1MB limit
    doc_type: str = Field("text", pattern=r"^[a-z_]+$")
    metadata: dict | None = None

    @field_validator("doc_type")
    @classmethod
    def validate_doc_type(cls, v: str) -> str:
        """Validate doc_type is in allowed list."""
        allowed_types = {"text", "markdown", "code", "note"}
        if v not in allowed_types:
            raise ValueError(f"doc_type must be one of: {allowed_types}")
        return v


class DocumentResponse(BaseModel):
    id: str
    title: str
    doc_type: str


class SearchRequest(BaseModel):
    query: str = Field(..., min_length=1, max_length=500)
    limit: int = Field(10, ge=1, le=100)  # Between 1 and 100
    semantic_ratio: float = Field(0.5, ge=0.0, le=1.0)  # Between 0.0 and 1.0
    doc_type: str | None = Field(None, pattern=r"^[a-z_]+$")

    @field_validator("doc_type")
    @classmethod
    def validate_doc_type(cls, v: str | None) -> str | None:
        """Validate doc_type is in allowed list if provided."""
        if v is None:
            return v
        allowed_types = {"text", "markdown", "code", "note"}
        if v not in allowed_types:
            raise ValueError(f"doc_type must be one of: {allowed_types}")
        return v


@router.post("", response_model=DocumentResponse)
@limiter.limit("60/minute")
async def create_document(
    request: Request,
    response: Response,
    doc: DocumentCreate,
    current_user: Annotated[User, Depends(get_current_user)],
    service: Annotated[SearchService, Depends(get_search_service)],
) -> DocumentResponse:
    """Index a new document for search."""
    try:
        doc_id = await service.index_document(
            user_id=str(current_user.id),
            title=doc.title,
            content=doc.content,
            doc_type=doc.doc_type,
            metadata=doc.metadata,
        )
        return DocumentResponse(
            id=doc_id,
            title=doc.title,
            doc_type=doc.doc_type,
        )
    except meilisearch.errors.MeilisearchCommunicationError:
        logger.error("Document indexing failed - Meilisearch unavailable")
        raise HTTPException(
            status_code=503,
            detail="Service temporarily unavailable",
        ) from None


@router.post("/search")
@limiter.limit("120/minute")
async def search_documents(
    request: Request,
    response: Response,
    body: SearchRequest,
    current_user: Annotated[User, Depends(get_current_user)],
    service: Annotated[SearchService, Depends(get_search_service)],
):
    """Search documents with hybrid search."""
    try:
        results = await service.search(
            user_id=str(current_user.id),
            query=body.query,
            limit=body.limit,
            semantic_ratio=body.semantic_ratio,
            doc_type=body.doc_type,
        )
        return {"results": results}
    except meilisearch.errors.MeilisearchCommunicationError:
        logger.error("Document search failed - Meilisearch unavailable")
        raise HTTPException(
            status_code=503,
            detail="Service temporarily unavailable",
        ) from None


@router.get("")
async def list_documents(
    current_user: Annotated[User, Depends(get_current_user)],
    service: Annotated[SearchService, Depends(get_search_service)],
    limit: int = 50,
    offset: int = 0,
):
    """List user's indexed documents."""
    try:
        documents = await service.list_documents(
            user_id=str(current_user.id),
            limit=limit,
            offset=offset,
        )
        return {"documents": documents}
    except meilisearch.errors.MeilisearchCommunicationError:
        logger.error("List documents failed - Meilisearch unavailable")
        raise HTTPException(
            status_code=503,
            detail="Service temporarily unavailable",
        ) from None


@router.delete("/{doc_id}")
@limiter.limit("30/minute")
async def delete_document(
    request: Request,
    response: Response,
    doc_id: str,
    current_user: Annotated[User, Depends(get_current_user)],
    service: Annotated[SearchService, Depends(get_search_service)],
):
    """Delete a document."""
    try:
        if not await service.delete_document(doc_id, str(current_user.id)):
            raise HTTPException(status_code=404, detail="Document not found")
        return {"status": "deleted"}
    except meilisearch.errors.MeilisearchCommunicationError:
        logger.error("Delete document failed - Meilisearch unavailable")
        raise HTTPException(
            status_code=503,
            detail="Service temporarily unavailable",
        ) from None
