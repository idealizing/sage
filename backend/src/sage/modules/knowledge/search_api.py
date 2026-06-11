"""Search API endpoints for RAG retrieval"""
from typing import List, Optional, Dict, Any

from fastapi import APIRouter, Depends, HTTPException, status, Query
from pydantic import BaseModel, Field
from datetime import datetime
import time

from sage.modules.auth import get_current_user
from sage.modules.knowledge.services.permission_service import permission_service
from sage.modules.knowledge.services.hybrid_retrieval import hybrid_retrieval


router = APIRouter(prefix="/search", tags=["search"])


class SearchRequest(BaseModel):
    """Search request body"""
    query: str = Field(..., min_length=1, max_length=1000)
    knowledge_base_ids: List[str] = Field(..., min_items=1)
    filters: Optional[Dict[str, Any]] = None
    top_k: Optional[int] = Field(10, ge=1, le=100)
    search_types: Optional[List[str]] = Field(
        default=["vector", "fulltext"],
        description="Search types: vector, fulltext, or both"
    )


class SearchChunkResponse(BaseModel):
    """Search chunk response"""
    chunk_id: str
    document_id: str
    knowledge_base_id: str
    content: str
    context_content: str
    page_start: int
    page_end: int
    section_path: List[str]
    score: float
    search_type: str


class SearchResponse(BaseModel):
    """Search response"""
    chunks: List[SearchChunkResponse]
    total: int
    query_time_ms: float
    search_types: List[str]


@router.post("/", response_model=SearchResponse)
async def search(
    request: SearchRequest,
    current_user: dict = Depends(get_current_user)
):
    """Hybrid search across knowledge bases"""
    user_id = current_user["id"]

    # Verify user has access to all specified knowledge bases
    for kb_id in request.knowledge_base_ids:
        if not await permission_service.can_access_knowledge_base(user_id, kb_id):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"No access to knowledge base {kb_id}"
            )

    # Perform hybrid search
    result = await hybrid_retrieval.search(
        query=request.query,
        knowledge_base_ids=request.knowledge_base_ids,
        filters=request.filters,
        top_k=request.top_k,
        search_types=request.search_types
    )

    return SearchResponse(
        chunks=[
            SearchChunkResponse(
                chunk_id=chunk.chunk_id,
                document_id=chunk.document_id,
                knowledge_base_id=chunk.knowledge_base_id,
                content=chunk.content,
                context_content=chunk.context_content,
                page_start=chunk.page_start,
                page_end=chunk.page_end,
                section_path=chunk.section_path,
                score=chunk.score,
                search_type=chunk.search_type
            )
            for chunk in result.chunks
        ],
        total=result.total,
        query_time_ms=result.query_time_ms,
        search_types=result.search_types
    )


@router.get("/health")
async def search_health():
    """Health check for search service"""
    return {"status": "healthy", "service": "hybrid_retrieval"}