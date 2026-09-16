"""Authenticated MCP tools for personal knowledge and memory."""

from __future__ import annotations

from typing import Any

from mcp.server.auth.middleware.auth_context import get_access_token
from mcp.server.auth.provider import AccessToken
from mcp.server.fastmcp import Context, FastMCP
from mcp.server.transport_security import TransportSecuritySettings

from sage.modules.knowledge.services.knowledge_service import knowledge_service
from sage.modules.knowledge.services.principal import Principal
from sage.modules.mcp_server.auth import SageApiKeyVerifier, principal_for_tool_body
from sage.modules.memory.memory_service import memory_service

mcp = FastMCP(
    "sage",
    streamable_http_path="/mcp",
    auth={
        "issuer_url": "https://lizhiqi.site/sage",
        "resource_server_url": "https://lizhiqi.site/sage/mcp",
        "required_scopes": [],
    },
    token_verifier=SageApiKeyVerifier(),
    transport_security=TransportSecuritySettings(
        enable_dns_rebinding_protection=True,
        allowed_hosts=["lizhiqi.site", "127.0.0.1:*", "localhost:*"],
    ),
)


async def _principal(_: Context) -> Principal:
    access_token: AccessToken | None = get_access_token()
    principal = await principal_for_tool_body(access_token)
    if principal is None:
        raise PermissionError("principal resolution failed")
    return principal


def _memory(record: Any) -> dict[str, Any]:
    return {
        "key": record.key,
        "content": record.content,
        "type": record.type,
        "confidence": record.confidence,
        "created_at": record.created_at,
        "score": record.score,
        "lifecycle": record.lifecycle,
        "is_pinned": record.is_pinned,
    }


@mcp.tool()
async def search_personal_knowledge(
    query: str,
    top_k: int = 5,
    *,
    ctx: Context,
) -> dict[str, Any]:
    """Search the owner's personal documents with hybrid retrieval."""
    principal = await _principal(ctx)
    result = await knowledge_service.search(
        query,
        principal=principal,
        top_k=min(max(top_k, 1), 10),
    )
    return {
        "chunks": [
            {
                "chunk_id": chunk.chunk_id,
                "document_id": chunk.document_id,
                "content": chunk.content,
                "context_content": chunk.context_content,
                "page_start": chunk.page_start,
                "page_end": chunk.page_end,
                "section_path": chunk.section_path,
                "score": round(chunk.score, 4),
                "search_type": chunk.search_type,
            }
            for chunk in result.chunks
        ],
        "total": result.total,
        "query_time_ms": round(result.query_time_ms),
    }


@mcp.tool()
async def get_personal_document(document_id: str, *, ctx: Context) -> dict[str, Any]:
    """Read metadata for one document owned by the agent owner."""
    document = await knowledge_service.get_document(
        document_id,
        principal=await _principal(ctx),
    )
    return {
        "id": document.id,
        "filename": document.filename,
        "file_type": document.file_type,
        "file_size": document.file_size,
        "status": document.status,
        "page_count": document.page_count,
        "chunk_count": document.chunk_count,
        "created_at": str(document.created_at),
    }


@mcp.tool()
async def get_personal_document_chunks(
    document_id: str,
    page: int = 1,
    page_size: int = 20,
    *,
    ctx: Context,
) -> dict[str, Any]:
    """Read a page of chunks from one owner document."""
    result = await knowledge_service.get_document_chunks(
        document_id,
        principal=await _principal(ctx),
        page=page,
        page_size=page_size,
    )
    return {
        "document_id": result.document_id,
        "chunks": [
            {
                "id": chunk.id,
                "chunk_index": chunk.chunk_index,
                "content": chunk.content,
                "page_start": chunk.page_start,
                "page_end": chunk.page_end,
                "token_count": chunk.token_count,
            }
            for chunk in result.chunks
        ],
        "total": result.total,
        "page": result.page,
        "page_size": result.page_size,
    }


@mcp.tool()
async def search_memory(query: str, limit: int = 5, *, ctx: Context) -> list[dict[str, Any]]:
    """Search active memories belonging to the agent owner."""
    records = await memory_service.search(
        query,
        principal=await _principal(ctx),
        limit=min(max(limit, 1), 20),
    )
    return [_memory(record) for record in records]


@mcp.tool()
async def save_memory(
    content: str,
    memory_type: str = "fact",
    confidence: float = 0.8,
    expires_at: str | None = None,
    expires_in_hours: float | None = None,
    expires_in_days: float | None = None,
    *,
    ctx: Context,
) -> str:
    """Save a permanent or expiring memory for the agent owner."""
    from sage.modules.memory.tools import _resolve_ttl_iso

    resolved_expiry = _resolve_ttl_iso(expires_at, expires_in_hours, expires_in_days)
    policy = {"kind": "ttl", "expires_at": resolved_expiry} if resolved_expiry else None
    return await memory_service.save(
        content,
        principal=await _principal(ctx),
        memory_type=memory_type,
        confidence=min(max(confidence, 0), 1),
        forget_policy=policy,
    )


@mcp.tool()
async def save_goal_memory(
    content: str,
    goal_description: str,
    max_age_days: int = 90,
    *,
    ctx: Context,
) -> str:
    """Save a task or goal memory that can later be completed."""
    policy = {
        "kind": "goal",
        "goal_description": goal_description,
        "completed": False,
        "completed_at": None,
        "max_age_days": max(max_age_days, 1),
    }
    return await memory_service.save(
        content,
        principal=await _principal(ctx),
        memory_type="goal",
        forget_policy=policy,
    )


@mcp.tool()
async def mark_memory_completed(key: str, *, ctx: Context) -> str:
    """Complete and forget a goal memory."""
    try:
        result = await memory_service.mark_goal_completed(
            key,
            principal=await _principal(ctx),
        )
    except ValueError as exc:
        return f"failed: {exc}"
    return f"memory {key} completed" if result else f"memory {key} not found"


@mcp.tool()
async def pin_memory(key: str, *, ctx: Context) -> str:
    """Protect a memory from automatic forgetting."""
    result = await memory_service.set_pinned(
        key,
        principal=await _principal(ctx),
        pinned=True,
    )
    return f"memory {key} pinned" if result else f"memory {key} not found"


@mcp.tool()
async def revive_memory(
    key: str,
    new_expires_in_days: float | None = None,
    new_expires_at: str | None = None,
    clear_policy: bool = False,
    pin_after_revive: bool = False,
    *,
    ctx: Context,
) -> str:
    """Restore a forgotten memory."""
    try:
        result = await memory_service.revive(
            key,
            principal=await _principal(ctx),
            new_expires_at=new_expires_at,
            new_expires_in_days=new_expires_in_days,
            clear_policy=clear_policy,
            pin_after_revive=pin_after_revive,
        )
    except ValueError as exc:
        return f"failed: {exc}"
    return f"memory {key} revived" if result else f"memory {key} not found"


@mcp.tool()
async def list_memories(
    memory_type: str | None = None,
    *,
    ctx: Context,
) -> list[dict[str, Any]]:
    """List the agent owner's active memories."""
    records = await memory_service.list(
        principal=await _principal(ctx),
        memory_type=memory_type,
    )
    return [_memory(record) for record in records]


@mcp.tool()
async def delete_memory(key: str, *, ctx: Context) -> str:
    """Permanently delete an owner memory."""
    await memory_service.delete(key, principal=await _principal(ctx))
    return f"memory {key} deleted"
