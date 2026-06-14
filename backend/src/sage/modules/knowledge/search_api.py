"""Search API endpoints for RAG retrieval.

Sprint 1: routes through :class:`KnowledgeService` so chat, web, and (future)
MCP all share the same canonical permission + audit + retrieval-log path.
HTTP shape is preserved exactly.
"""
from typing import List, Optional, Dict, Any

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field

from sage.modules.auth.dependencies import get_current_principal
from sage.modules.knowledge.services.knowledge_service import knowledge_service
from sage.modules.knowledge.services.principal import Principal


router = APIRouter(prefix="/search", tags=["search"])


class SearchRequest(BaseModel):
    """Search request body"""
    query: str = Field(..., min_length=1, max_length=1000)
    knowledge_base_ids: List[str] = Field(..., min_items=1)
    workspace_id: Optional[str] = Field(
        None,
        description="Workspace context. Optional for backwards compatibility — if omitted, "
                    "the first requested KB's workspace is used.",
    )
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
    principal: Principal = Depends(get_current_principal),
):
    """Hybrid search across knowledge bases (user principal, source='web')."""
    # Determine workspace_id from the first requested KB if not provided.
    # The service layer will perform permission resolution against the
    # principal's allowed scope and audit the call.
    workspace_id = request.workspace_id
    if not workspace_id:
        # Best-effort: peek at the first KB to derive a workspace_id. If
        # the KB doesn't exist (or the principal can't see it), we short-
        # circuit to an empty result instead of passing a blank
        # workspace_id into resolve_kb_scope (which would 500).
        from sage.core.database import pool
        async with pool.connection() as conn:
            row = await (await conn.execute(
                "SELECT workspace_id FROM knowledge_bases WHERE id = %s",
                (request.knowledge_base_ids[0],),
            )).fetchone()
        if not row:
            return SearchResponse(
                chunks=[], total=0, query_time_ms=0.0, search_types=[],
            )
        workspace_id = str(row[0])

    result = await knowledge_service.search(
        request.query,
        principal=principal,
        workspace_id=workspace_id,
        knowledge_base_ids=request.knowledge_base_ids,
        top_k=request.top_k or 10,
        search_types=request.search_types,
    )

    if not result.chunks and principal.is_user and not result.search_types:
        # Soft-respond with empty result; HTTP layer doesn't need to fail.
        pass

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
                search_type=chunk.search_type,
            )
            for chunk in result.chunks
        ],
        total=result.total,
        query_time_ms=result.query_time_ms,
        search_types=result.search_types,
    )


@router.get("/health")
async def search_health():
    """Health check for search service"""
    return {"status": "healthy", "service": "hybrid_retrieval"}
