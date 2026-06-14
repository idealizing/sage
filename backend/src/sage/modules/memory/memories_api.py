"""REST CRUD for the per-user memory store — /api/v1/memories.

The legacy ``/memory-viz`` module mounts at ``/api/v1/memory-viz`` and is
limited to PCA/UMAP/t-SNE visualization + a single DELETE endpoint that
inlines vector-cleanup. This router is the canonical management surface:
list with search/filter/pagination, get-by-key, create, partial update,
delete (vector cleanup handled by ``MemoryService.delete``).

Principal scope: each endpoint builds ``Principal.user(user_id, source="web")``.
``MemoryService._ns`` namespaces by ``user_id`` so cross-user access is
structurally impossible — a user can only see and modify their own memory.
"""
from __future__ import annotations

import urllib.parse

from fastapi import APIRouter, Depends, HTTPException, Query, status

from sage.modules.auth import get_current_user
from sage.modules.knowledge.services.principal import Principal
from sage.modules.memory.memory_service import MemoryRecord, memory_service
from sage.modules.memory.schemas import (
    MemoryCreateRequest,
    MemoryDetail,
    MemoryListResponse,
    MemoryStatsResponse,
    MemoryUpdateRequest,
)

router = APIRouter(prefix="/memories", tags=["记忆管理"])


def _principal(user: dict) -> Principal:
    return Principal.user(user["id"], source="web")


def _to_detail(record: MemoryRecord) -> MemoryDetail:
    return MemoryDetail(
        key=record.key,
        type=record.type,  # validated by Literal at construction; runtime safe
        content=record.content,
        keyword=record.keyword,
        confidence=record.confidence,
        source_session=record.source_session,
        source=record.source,
        entities=record.entities,
        metadata=record.metadata,
        created_at=record.created_at,
        updated_at=record.updated_at,
        score=record.score,
    )


@router.get("", response_model=MemoryListResponse)
async def list_memories(
    query: str | None = Query(None, description="语义搜索关键词"),
    type: str | None = Query(None, description="记忆类型过滤"),
    source: str | None = Query(None, description="来源过滤 (chat/mcp/web)"),
    min_confidence: float | None = Query(None, ge=0.0, le=1.0),
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=200),
    current_user: dict = Depends(get_current_user),
):
    """Paginated memory list with optional semantic search and filters.

    ``total`` reflects the count after filters but before pagination so
    the UI can render correct page counts. When ``query`` is provided the
    list is ordered by similarity score; otherwise by store-native order.
    """
    records, total = await memory_service.list_paginated(
        principal=_principal(current_user),
        query=query,
        memory_type=type,
        source=source,
        min_confidence=min_confidence,
        page=page,
        page_size=page_size,
    )
    return MemoryListResponse(
        items=[_to_detail(r) for r in records],
        total=total,
        page=page,
        page_size=page_size,
    )


@router.get("/stats", response_model=MemoryStatsResponse)
async def get_memory_stats(current_user: dict = Depends(get_current_user)):
    """Per-type and per-source counts for the management UI's stats strip."""
    data = await memory_service.stats(principal=_principal(current_user))
    return MemoryStatsResponse(**data)


@router.post("", response_model=MemoryDetail, status_code=status.HTTP_201_CREATED)
async def create_memory(
    payload: MemoryCreateRequest,
    current_user: dict = Depends(get_current_user),
):
    """Manually create a memory. Mostly used by the management UI's
    "+ 新建记忆" form; chat/MCP write via their own tool paths."""
    principal = _principal(current_user)
    metadata = dict(payload.metadata or {})
    # Pin the source so this entry is filterable as a web-management write.
    metadata.setdefault("source", "web")
    key = await memory_service.save(
        payload.content,
        principal=principal,
        memory_type=payload.type,
        confidence=payload.confidence,
        source_session=payload.source_session,
        entities=payload.entities,
        metadata=metadata,
    )
    record = await memory_service.get(key, principal=principal)
    if record is None:
        # Race: stored but lookup failed. Surface as 500 — the audit row
        # already records the write so the data is recoverable.
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Memory was created but could not be read back"
        )
    return _to_detail(record)


@router.get("/{key:path}", response_model=MemoryDetail)
async def get_memory(
    key: str,
    current_user: dict = Depends(get_current_user),
):
    """Fetch a single memory by key — used by the detail drawer."""
    decoded = urllib.parse.unquote(key)
    record = await memory_service.get(decoded, principal=_principal(current_user))
    if record is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Memory not found"
        )
    return _to_detail(record)


@router.patch("/{key:path}", response_model=MemoryDetail)
async def update_memory(
    key: str,
    payload: MemoryUpdateRequest,
    current_user: dict = Depends(get_current_user),
):
    """Partial update — only non-None fields are applied. Content edits
    trigger a fresh keyword extraction and re-embed via langgraph's
    ``index_config['fields'] == ['content']``."""
    decoded = urllib.parse.unquote(key)
    record = await memory_service.update(
        decoded,
        principal=_principal(current_user),
        content=payload.content,
        confidence=payload.confidence,
        entities=payload.entities,
        metadata=payload.metadata,
    )
    if record is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Memory not found"
        )
    return _to_detail(record)


@router.delete("/{key:path}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_memory(
    key: str,
    current_user: dict = Depends(get_current_user),
):
    """Delete via ``MemoryService.delete``, which removes both the kv row
    and the ``store_vectors`` row in one logical operation."""
    decoded = urllib.parse.unquote(key)
    await memory_service.delete(decoded, principal=_principal(current_user))
    return None
