"""FastMCP server exposing Sage Knowledge & Memory as 8 MCP tools.

Auth model (Sprint 2 final):
  - :class:`SageApiKeyVerifier` runs at the MCP protocol level via FastMCP's
    ``BearerAuthBackend`` + ``auth=`` setting. This means ``initialize``,
    ``tools/list``, ``ping``, and every ``tools/call`` are authenticated
    uniformly. Invalid / revoked / expired / suspended-agent keys are
    rejected with 401 before the request reaches a tool body.
  - Inside each tool body we read the FastMCP-injected :class:`AccessToken`
    via ``get_access_token()``, then look up the bound user_id (cached
    in-process) to build a :class:`Principal` for the capability services.

**CRITICAL contract:** NONE of the public tool schemas accept a
``knowledge_base_ids`` parameter. The LLM/agent cannot widen scope; the
server-side ``PermissionService.resolve_kb_scope`` enforces the bound
``agents.allowed_kb_ids`` on every call. FastMCP hides the ``Context``
parameter from the schema, so it never appears in the JSON Schema the
agent sees.

The 8 tools:

  Knowledge (4):
    - search_knowledge(query, top_k)         → hybrid search
    - get_document(document_id)               → single doc metadata
    - get_document_chunks(document_id, page)  → paginated chunks
    - list_knowledge_bases()                  → KBs the agent can see

  Memory (4):
    - search_memory(query, limit)             → search
    - save_memory(content, type, confidence)  → write
    - list_memories(type?)                    → list
    - delete_memory(key)                      → delete
"""
from __future__ import annotations

from typing import Any, Dict, List, Optional

from mcp.server.auth.middleware.auth_context import get_access_token
from mcp.server.auth.provider import AccessToken
from mcp.server.fastmcp import Context, FastMCP
from mcp.server.transport_security import TransportSecuritySettings

from sage.modules.knowledge.services.knowledge_service import (
    ResourceNotFound,
    knowledge_service,
)
from sage.modules.knowledge.services.principal import Principal
from sage.modules.mcp_server.auth import (
    SageApiKeyVerifier,
    principal_for_tool_body,
)
from sage.modules.memory.memory_service import memory_service

# streamable_http_path='/sage/mcp' — full path as received from nginx.
# nginx proxies /sage/mcp without rewrite to avoid 421 issues.
mcp = FastMCP(
    "sage",
    streamable_http_path="/sage/mcp",
    # ``auth=`` enables the BearerAuthBackend + AuthContextMiddleware so the
    # TokenVerifier runs on EVERY request (not just tool calls). The
    # issuer_url / resource_server_url values are placeholders — we run
    # as a Resource Server only, with a custom verifier that doesn't
    # consult an external OAuth issuer.
    auth={
        "issuer_url": "https://lizhiqi.site/sage",
        "resource_server_url": "https://lizhiqi.site/sage/mcp",
        "required_scopes": [],
    },
    token_verifier=SageApiKeyVerifier(),
    # DNS rebinding protection — allow the production domain.
    # FastMCP defaults to localhost-only when host="127.0.0.1";
    # we run behind nginx on 0.0.0.0 so we must list lizhiqi.site.
    transport_security=TransportSecuritySettings(
        enable_dns_rebinding_protection=True,
        allowed_hosts=["lizhiqi.site", "127.0.0.1:*", "localhost:*"],
    ),
)


# -----------------------------------------------------------------------------
# Helpers
# -----------------------------------------------------------------------------

async def _principal_from_ctx(ctx: Context) -> Principal:
    """Resolve the caller's Principal from the FastMCP-injected access token.

    Auth has already passed at the protocol layer (TokenVerifier rejected
    invalid keys before this). We just need to build the Principal for
    the capability services.
    """
    access_token: Optional[AccessToken] = get_access_token()
    principal = await principal_for_tool_body(access_token)
    if principal is None:
        # The verifier should have rejected this; defensive guard.
        raise PermissionError("principal resolution failed")
    return principal


async def _workspace_for_agent(principal: Principal) -> str:
    """Get the workspace_id for the bound agent (used as the
    ``workspace_id`` parameter to KnowledgeService.search)."""
    if principal.agent_id is None:
        raise ResourceNotFound("principal has no agent_id")
    # Use the cached lookup from auth.principal_for_tool_body
    from sage.modules.mcp_server.auth import _agent_info_cache
    cached = _agent_info_cache.get(principal.agent_id)
    if cached:
        return cached[1]
    # Fallback: direct DB query (cache miss / cold)
    from sage.core.database import pool
    async with pool.connection() as conn:
        row = await (await conn.execute(
            "SELECT workspace_id FROM agents WHERE id = %s", (principal.agent_id,),
        )).fetchone()
    if not row:
        raise ResourceNotFound(f"agent {principal.agent_id} not found")
    return str(row[0])


def _search_chunk_to_dict(chunk) -> Dict[str, Any]:
    return {
        "chunk_id": chunk.chunk_id,
        "document_id": chunk.document_id,
        "knowledge_base_id": chunk.knowledge_base_id,
        "content": chunk.content,
        "context_content": chunk.context_content,
        "page_start": chunk.page_start,
        "page_end": chunk.page_end,
        "section_path": chunk.section_path,
        "score": round(float(chunk.score), 4),
        "search_type": chunk.search_type,
    }


def _kb_to_dict(kb) -> Dict[str, Any]:
    return {
        "id": kb.id,
        "name": kb.name,
        "description": kb.description,
        "status": kb.status,
        "role": kb.role,
        "created_at": str(kb.created_at) if kb.created_at else None,
        "updated_at": str(kb.updated_at) if kb.updated_at else None,
        "document_count": kb.document_count,
        "ready_document_count": kb.ready_document_count,
        "processing_document_count": kb.processing_document_count,
        "failed_document_count": kb.failed_document_count,
        "chunk_count": kb.chunk_count,
        "total_size_bytes": kb.total_size_bytes,
        "agent_count": kb.agent_count,
    }


def _memory_to_dict(r) -> Dict[str, Any]:
    return {
        "key": r.key,
        "content": r.content,
        "type": r.type,
        "confidence": r.confidence,
        "created_at": r.created_at,
        "score": r.score,
    }


# -----------------------------------------------------------------------------
# Knowledge tools (4)
# -----------------------------------------------------------------------------

@mcp.tool()
async def search_knowledge(
    query: str,
    top_k: int = 5,
    *,
    ctx: Context,
) -> Dict[str, Any]:
    """Search the agent's allowed knowledge bases via hybrid retrieval.

    Args:
        query: the retrieval question (1-1000 chars)
        top_k: number of chunks to return (1-10)

    Returns:
        Dict with ``chunks`` (list of chunk dicts), ``total`` (int),
        ``query_time_ms`` (int). Empty ``chunks`` is a valid no-match
        response — the agent should not retry.
    """
    principal = await _principal_from_ctx(ctx)
    workspace_id = await _workspace_for_agent(principal)
    capped = min(max(1, top_k), 10)
    result = await knowledge_service.search(
        query,
        principal=principal,
        workspace_id=workspace_id,
        knowledge_base_ids=None,  # server resolves from allowed_kb_ids
        top_k=capped,
    )
    return {
        "chunks": [_search_chunk_to_dict(c) for c in result.chunks],
        "total": result.total,
        "query_time_ms": result.query_time_ms,
    }


@mcp.tool()
async def get_document(
    document_id: str,
    *,
    ctx: Context,
) -> Dict[str, Any]:
    """Get document metadata by id. 404 if not found, 403 if not in scope."""
    principal = await _principal_from_ctx(ctx)
    doc = await knowledge_service.get_document(document_id, principal=principal)
    return {
        "id": doc.id,
        "knowledge_base_id": doc.knowledge_base_id,
        "filename": doc.filename,
        "file_type": doc.file_type,
        "status": doc.status,
        "current_revision_id": doc.current_revision_id,
        "created_at": str(doc.created_at) if doc.created_at else None,
        "job_status": doc.job_status,
        "job_progress": doc.job_progress,
        "error_message": doc.error_message,
    }


@mcp.tool()
async def get_document_chunks(
    document_id: str,
    page: int = 1,
    page_size: int = 20,
    *,
    ctx: Context,
) -> Dict[str, Any]:
    """Get paginated chunks of a document."""
    principal = await _principal_from_ctx(ctx)
    result = await knowledge_service.get_document_chunks(
        document_id, principal=principal, page=page, page_size=page_size,
    )
    return {
        "document_id": result.document_id,
        "chunks": [
            {
                "id": c.id,
                "chunk_index": c.chunk_index,
                "content": c.content,
                "page_start": c.page_start,
                "page_end": c.page_end,
                "token_count": c.token_count,
            }
            for c in result.chunks
        ],
        "total": result.total,
        "page": result.page,
        "page_size": result.page_size,
    }


@mcp.tool()
async def list_knowledge_bases(
    *,
    ctx: Context,
) -> List[Dict[str, Any]]:
    """List KBs the bound agent is allowed to access in its workspace."""
    principal = await _principal_from_ctx(ctx)
    workspace_id = await _workspace_for_agent(principal)
    kbs = await knowledge_service.list_knowledge_bases(workspace_id, principal=principal)
    return [_kb_to_dict(kb) for kb in kbs]


# -----------------------------------------------------------------------------
# Memory tools (rc.2:8 个 —— 4 老 + 4 生命周期)
# -----------------------------------------------------------------------------

@mcp.tool()
async def search_memory(
    query: str,
    limit: int = 5,
    *,
    ctx: Context,
) -> List[Dict[str, Any]]:
    """Search the bound user's active memory by semantic / keyword query.

    Forgotten memories are excluded by design (rc.2 invariant #1).
    """
    principal = await _principal_from_ctx(ctx)
    records = await memory_service.search(query, principal=principal, limit=limit)
    return [_memory_to_dict(r) for r in records]


@mcp.tool()
async def save_memory(
    content: str,
    memory_type: str = "fact",
    confidence: float = 0.8,
    expires_at: Optional[str] = None,
    expires_in_hours: Optional[float] = None,
    expires_in_days: Optional[float] = None,
    *,
    ctx: Context,
) -> str:
    """Save a memory to the bound user's namespace.

    Temporary memories should set ``expires_in_days`` (or ``expires_in_hours``)
    to enable automatic forgetting — preferred over computing a UTC ISO
    string yourself. For permanent memories, leave all expires_* unset.

    For task/goal-style memories, use ``save_goal_memory`` instead.

    Args:
        content: the memory content (1-4000 chars recommended)
        memory_type: entity / preference / fact / event
        confidence: 0.0-1.0
        expires_at: ISO 8601 with timezone, must be in the future
        expires_in_hours: relative hours (>0)
        expires_in_days: relative days (>0). The three expires_* are mutually exclusive.

    Returns:
        The new memory's key (use it with delete_memory or pin_memory).
    """
    from sage.modules.memory.tools import _resolve_ttl_iso

    principal = await _principal_from_ctx(ctx)
    iso = _resolve_ttl_iso(expires_at, expires_in_hours, expires_in_days)
    forget_policy = {"kind": "ttl", "expires_at": iso} if iso else None
    return await memory_service.save(
        content,
        principal=principal,
        memory_type=memory_type,
        confidence=confidence,
        forget_policy=forget_policy,
    )


@mcp.tool()
async def save_goal_memory(
    content: str,
    goal_description: str,
    max_age_days: int = 90,
    *,
    ctx: Context,
) -> str:
    """Save a goal-type memory (task / plan / reminder).

    The memory is forgotten in two cases:
    - User/agent calls ``mark_memory_completed(key)`` when the goal is done
    - ``max_age_days`` is exceeded (fallback to prevent stale goals)

    Args:
        content: memory content (e.g. "remind user to buy milk")
        goal_description: completion criterion (e.g. "user purchased milk")
        max_age_days: fallback TTL in days (>=1, default 90)

    Returns:
        The new memory's key.
    """
    principal = await _principal_from_ctx(ctx)
    forget_policy = {
        "kind": "goal",
        "goal_description": goal_description,
        "completed": False,
        "completed_at": None,
        "max_age_days": max_age_days,
    }
    return await memory_service.save(
        content,
        principal=principal,
        memory_type="goal",
        forget_policy=forget_policy,
    )


@mcp.tool()
async def mark_memory_completed(
    key: str,
    *,
    ctx: Context,
) -> str:
    """Mark a goal memory as completed — immediately removes it from the
    active retrieval pool (revivable via revive_memory). Goal-type only.
    """
    principal = await _principal_from_ctx(ctx)
    try:
        result = await memory_service.mark_goal_completed(key, principal=principal)
    except ValueError as e:
        return f"failed: {e}"
    if result is None:
        return f"memory {key} not found"
    return f"goal memory {key} completed and forgotten"


@mcp.tool()
async def pin_memory(
    key: str,
    *,
    ctx: Context,
) -> str:
    """Pin a memory to exempt it from all auto-forgetting policies."""
    principal = await _principal_from_ctx(ctx)
    result = await memory_service.set_pinned(key, principal=principal, pinned=True)
    if result is None:
        return f"memory {key} not found"
    return f"memory {key} pinned"


@mcp.tool()
async def revive_memory(
    key: str,
    new_expires_in_days: Optional[float] = None,
    new_expires_at: Optional[str] = None,
    clear_policy: bool = False,
    pin_after_revive: bool = False,
    *,
    ctx: Context,
) -> str:
    """Revive a forgotten memory.

    For TTL memories, you must pass ONE of:
    - ``new_expires_in_days`` (recommended) / ``new_expires_at``
    - ``clear_policy=True``
    - ``pin_after_revive=True`` (implies clear_policy)

    Goal memories auto-clear ``completed`` and refresh ``created_at``.
    """
    principal = await _principal_from_ctx(ctx)
    try:
        result = await memory_service.revive(
            key,
            principal=principal,
            new_expires_at=new_expires_at,
            new_expires_in_days=new_expires_in_days,
            clear_policy=clear_policy,
            pin_after_revive=pin_after_revive,
        )
    except ValueError as e:
        return f"failed: {e}"
    if result is None:
        return f"memory {key} not found"
    return f"memory {key} revived"


@mcp.tool()
async def list_memories(
    memory_type: Optional[str] = None,
    *,
    ctx: Context,
) -> List[Dict[str, Any]]:
    """List active memories in the bound user's namespace, optionally filtered by type."""
    principal = await _principal_from_ctx(ctx)
    records = await memory_service.list(principal=principal, memory_type=memory_type)
    return [_memory_to_dict(r) for r in records]


@mcp.tool()
async def delete_memory(
    key: str,
    *,
    ctx: Context,
) -> str:
    """Permanently delete a memory (NOT revivable).

    For task completion or "I no longer need this", prefer
    ``mark_memory_completed`` (goal memories) or revival-aware UI flows.
    Use ``delete_memory`` only for explicit "permanently erase" requests.
    The bound user can only delete memories in their own namespace.
    """
    principal = await _principal_from_ctx(ctx)
    await memory_service.delete(key, principal=principal)
    return f"memory {key} deleted"
