"""Management API for the Sage MCP Server.

Mounted at ``/api/v1/sage-mcp`` (the prefix avoids collision with the
existing ``/api/v1/mcp`` admin-only MCP server manager).

All endpoints require a JWT-authenticated user (``get_current_user``) AND
a workspace-admin role check (the JWT alone is not enough; the user must
be owner/admin of the target workspace).

Sprint 0 additions (frontend "Agent 管理" MVP):
  - P0 #1  list_agents returns ``AgentListItem`` with key_count / active_key_count / last_used_at
  - P0 #2  create/update_agent accept ``knowledge_scope`` ("all" | "subset")
  - P1 #9  create/update_agent validate that submitted KB ids exist and belong to the workspace
  - P0 #4  ``GET /agents/{id}/connection-info`` endpoint removed (Pydantic model also removed)
  - P1 #5  ``GET /config`` endpoint exposed for frontend to fetch the public MCP URL

Endpoints:
  GET    /config                   — public MCP URL (and warning header when unconfigured)
  POST   /agents                   — create agent
  GET    /agents                   — list agents in workspace (with Key aggregation)
  GET    /agents/{id}              — agent detail + keys (no plaintext)
  PATCH  /agents/{id}              — update name / description / kb scope / status
  DELETE /agents/{id}              — soft delete (status='suspended')
  POST   /agents/{id}/keys         — create key (returns plaintext ONCE)
  GET    /agents/{id}/keys         — list keys (prefix + last_used_at, no plaintext)
  DELETE /keys/{id}                — revoke key (revoked_at=NOW())
"""
from __future__ import annotations

import uuid
from typing import Any, List, Optional, Sequence

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status

from sage.core.database import pool
from sage.core.settings import settings
from sage.modules.auth.dependencies import get_current_principal
from sage.modules.knowledge.services.permission_service import permission_service
from sage.modules.knowledge.services.principal import Principal
from sage.modules.mcp_server import auth as mcp_auth
from sage.modules.mcp_server.schemas import (
    AgentCreate,
    AgentDetailResponse,
    AgentKeyCreate,
    AgentKeyCreateResponse,
    AgentKeyListItem,
    AgentListItem,
    AgentResponse,
    AgentUpdate,
    McpConfigResponse,
)

router = APIRouter(prefix="/sage-mcp", tags=["sage-mcp"])


# =============================================================================
# Helpers
# =============================================================================

async def _require_workspace_admin(principal: Principal, workspace_id: str) -> None:
    """Workspace admin/owner required. Raises 403 otherwise."""
    if not await permission_service.check_workspace_access(
        principal.user_id, workspace_id, ["owner", "admin"]
    ):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="workspace admin role required",
        )


async def _validate_kb_scope(
    conn,
    workspace_id: str,
    kb_ids: Sequence[str],
) -> None:
    """P1 #9: confirm every submitted KB id exists, is active, and belongs to
    the target workspace. Raises 400 with the list of invalid ids."""
    if not kb_ids:
        return
    rows = await (await conn.execute(
        """
        SELECT id FROM knowledge_bases
        WHERE workspace_id = %s AND status = 'active' AND id = ANY(%s::uuid[])
        """,
        (workspace_id, list(kb_ids)),
    )).fetchall()
    valid = {str(r[0]) for r in rows}
    invalid = [k for k in kb_ids if k not in valid]
    if invalid:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=(
                f"some knowledge_base_ids are missing, archived, or not in this "
                f"workspace: {sorted(invalid)}"
            ),
        )


def _row_to_agent_response(row: dict) -> AgentResponse:
    return AgentResponse(
        id=row["id"],
        name=row["name"],
        description=row.get("description"),
        workspace_id=row["workspace_id"],
        owner_user_id=row["owner_user_id"],
        allowed_kb_ids=row.get("allowed_kb_ids"),
        status=row["status"],
        created_at=row["created_at"],
        updated_at=row["updated_at"],
    )


def _row_to_agent_list_item(row: dict) -> AgentListItem:
    return AgentListItem(
        id=row["id"],
        name=row["name"],
        description=row.get("description"),
        workspace_id=row["workspace_id"],
        owner_user_id=row["owner_user_id"],
        allowed_kb_ids=row.get("allowed_kb_ids"),
        status=row["status"],
        created_at=row["created_at"],
        updated_at=row["updated_at"],
        key_count=int(row.get("key_count") or 0),
        active_key_count=int(row.get("key_count") or 0),  # alias of key_count
        last_used_at=row.get("last_used_at"),
    )


def _row_to_key_list_item(row: dict) -> AgentKeyListItem:
    return AgentKeyListItem(
        id=row["id"],
        name=row["name"],
        key_prefix=row["key_prefix"],
        created_at=row["created_at"],
        last_used_at=row.get("last_used_at"),
        expires_at=row.get("expires_at"),
        revoked_at=row.get("revoked_at"),
    )


def _resolve_kb_ids(payload) -> Optional[List[str]]:
    """P0 #2: pick the right ``allowed_kb_ids`` to write, based on knowledge_scope.

    Returns:
      - ``None``           → caller wants "all KBs" (set column to NULL)
      - ``[<uuid>...]``    → caller wants this subset
      - ``None`` (caller passed nothing)   → don't touch the column (sentinel)
    """
    if payload.knowledge_scope == "all":
        return None  # explicit "set NULL"
    if payload.knowledge_scope == "subset":
        return [str(x) for x in payload.allowed_kb_ids]
    # Legacy path: caller passed only allowed_kb_ids
    if payload.allowed_kb_ids is not None:
        return [str(x) for x in payload.allowed_kb_ids]
    return _SENTINEL_NO_CHANGE  # type: ignore[return-value]


# Sentinel for "caller didn't ask us to touch KB scope".
_SENTINEL_NO_CHANGE = object()


# =============================================================================
# /config (P1 #5)
# =============================================================================

@router.get("/config", response_model=McpConfigResponse)
async def get_mcp_config(request: Request) -> Response:
    """Public MCP connection metadata for the frontend.

    When ``MCP_PUBLIC_URL`` is set, returns that exact URL. Otherwise
    returns a fallback derived from the request Host header (intended
    for local dev / demo only) plus ``mcp_url_configured=false`` and a
    warning response header.
    """
    configured = bool(settings.mcp_public_url)
    if configured:
        mcp_url = f"{settings.mcp_public_url.rstrip('/')}/mcp"
        fallback = None
    else:
        # Derive from request Host (e.g. "https://lizhiqi.site" + "/mcp").
        # The frontend can show this in dev but should display a warning.
        host = request.headers.get("host", "127.0.0.1:8888")
        scheme = request.url.scheme or "http"
        mcp_url = f"{scheme}://{host}/mcp"
        fallback = mcp_url

    body = McpConfigResponse(
        mcp_url=mcp_url,
        mcp_path="/mcp",
        transport="streamable-http",
        authentication="bearer",
        mcp_url_configured=configured,
        fallback_url=fallback,
    )
    headers: dict[str, str] = {}
    if not configured:
        headers["X-Mcp-Url-Warning"] = "unconfigured"
    return Response(
        content=body.model_dump_json(),
        media_type="application/json",
        headers=headers,
    )


# =============================================================================
# Agent CRUD
# =============================================================================

@router.post("/agents", response_model=AgentResponse, status_code=201)
async def create_agent(
    payload: AgentCreate,
    principal: Principal = Depends(get_current_principal),
) -> AgentResponse:
    await _require_workspace_admin(principal, str(payload.workspace_id))

    # Resolve what to write to allowed_kb_ids.
    # For CREATE: caller did NOT pass knowledge_scope/allowed_kb_ids → write NULL (no restriction).
    #            caller passed knowledge_scope='all' → write NULL.
    #            caller passed knowledge_scope='subset' (or legacy allowed_kb_ids) → write the list.
    new_kb_ids: Optional[List[str]] = None
    if payload.knowledge_scope == "subset":
        new_kb_ids = [str(x) for x in payload.allowed_kb_ids]
    elif payload.allowed_kb_ids is not None:
        new_kb_ids = [str(x) for x in payload.allowed_kb_ids]
    # else: new_kb_ids stays None (no restriction)

    # P1 #9: validate KBs only when the caller actually constrained them.
    need_validation = new_kb_ids is not None
    if need_validation:
        async with pool.connection() as conn:
            await _validate_kb_scope(conn, str(payload.workspace_id), new_kb_ids or [])
            # Reuse the same connection for the INSERT.
            try:
                row = await (await conn.execute(
                    """
                    INSERT INTO agents (id, name, description, owner_user_id,
                                        workspace_id, allowed_kb_ids, status,
                                        created_at, updated_at)
                    VALUES (%s, %s, %s, %s, %s, %s, 'active', NOW(), NOW())
                    RETURNING id, name, description, owner_user_id, workspace_id,
                              allowed_kb_ids, status, created_at, updated_at
                    """,
                    (
                        str(uuid.uuid4()),
                        payload.name,
                        payload.description,
                        principal.user_id,
                        str(payload.workspace_id),
                        new_kb_ids,
                    ),
                )).fetchone()
            except Exception as e:
                if "uq_agents_workspace_name" in str(e) or "duplicate key" in str(e).lower():
                    raise HTTPException(
                        status_code=status.HTTP_409_CONFLICT,
                        detail="an agent with this name already exists in the workspace",
                    )
                raise
    else:
        # knowledge_scope='all' or unset → no KB validation needed.
        agent_id = uuid.uuid4()
        async with pool.connection() as conn:
            try:
                row = await (await conn.execute(
                    """
                    INSERT INTO agents (id, name, description, owner_user_id,
                                        workspace_id, allowed_kb_ids, status,
                                        created_at, updated_at)
                    VALUES (%s, %s, %s, %s, %s, %s, 'active', NOW(), NOW())
                    RETURNING id, name, description, owner_user_id, workspace_id,
                              allowed_kb_ids, status, created_at, updated_at
                    """,
                    (
                        str(agent_id),
                        payload.name,
                        payload.description,
                        principal.user_id,
                        str(payload.workspace_id),
                        new_kb_ids,  # None for "all" — sets column to NULL
                    ),
                )).fetchone()
            except Exception as e:
                if "uq_agents_workspace_name" in str(e) or "duplicate key" in str(e).lower():
                    raise HTTPException(
                        status_code=status.HTTP_409_CONFLICT,
                        detail="an agent with this name already exists in the workspace",
                    )
                raise

    cols = ["id", "name", "description", "owner_user_id", "workspace_id",
            "allowed_kb_ids", "status", "created_at", "updated_at"]
    return _row_to_agent_response(dict(zip(cols, row)))


@router.get("/agents", response_model=List[AgentListItem])
async def list_agents(
    workspace_id: str,
    principal: Principal = Depends(get_current_principal),
) -> List[AgentListItem]:
    """P0 #1: list agents WITH aggregated key counters (no N+1 from frontend)."""
    await _require_workspace_admin(principal, workspace_id)
    async with pool.connection() as conn:
        rows = await (await conn.execute(
            """
            SELECT
                a.id, a.name, a.description, a.owner_user_id, a.workspace_id,
                a.allowed_kb_ids, a.status, a.created_at, a.updated_at,
                -- Live keys: not revoked, not expired, agent active
                COUNT(k.id) FILTER (
                    WHERE k.revoked_at IS NULL
                      AND (k.expires_at IS NULL OR k.expires_at > NOW())
                ) AS key_count,
                -- max(last_used_at) over all keys (revoked or not) for "last activity"
                MAX(k.last_used_at) AS last_used_at
            FROM agents a
            LEFT JOIN agent_api_keys k ON k.agent_id = a.id
            WHERE a.workspace_id = %s
            GROUP BY a.id
            ORDER BY a.created_at DESC
            """,
            (workspace_id,),
        )).fetchall()
    cols = [
        "id", "name", "description", "owner_user_id", "workspace_id",
        "allowed_kb_ids", "status", "created_at", "updated_at",
        "key_count", "last_used_at",
    ]
    return [_row_to_agent_list_item(dict(zip(cols, r))) for r in rows]


@router.get("/agents/{agent_id}", response_model=AgentDetailResponse)
async def get_agent(
    agent_id: str,
    principal: Principal = Depends(get_current_principal),
) -> AgentDetailResponse:
    async with pool.connection() as conn:
        agent_row = await (await conn.execute(
            """
            SELECT id, name, description, owner_user_id, workspace_id,
                   allowed_kb_ids, status, created_at, updated_at
            FROM agents WHERE id = %s
            """,
            (agent_id,),
        )).fetchone()
        if not agent_row:
            raise HTTPException(404, "agent not found")
        agent = _row_to_agent_response(dict(zip(
            ["id", "name", "description", "owner_user_id", "workspace_id",
             "allowed_kb_ids", "status", "created_at", "updated_at"],
            agent_row,
        )))
        await _require_workspace_admin(principal, str(agent.workspace_id))

        key_rows = await (await conn.execute(
            """
            SELECT id, name, key_prefix, created_at, last_used_at,
                   expires_at, revoked_at
            FROM agent_api_keys WHERE agent_id = %s
            ORDER BY created_at DESC
            """,
            (agent_id,),
        )).fetchall()
    key_cols = ["id", "name", "key_prefix", "created_at",
                "last_used_at", "expires_at", "revoked_at"]
    return AgentDetailResponse(
        **agent.model_dump(),
        keys=[_row_to_key_list_item(dict(zip(key_cols, r))) for r in key_rows],
    )


@router.patch("/agents/{agent_id}", response_model=AgentResponse)
async def update_agent(
    agent_id: str,
    payload: AgentUpdate,
    principal: Principal = Depends(get_current_principal),
) -> AgentResponse:
    """P0 #2: ``knowledge_scope`` is the canonical way to change KB scope.

    - ``knowledge_scope="all"``     → ``allowed_kb_ids = NULL``
    - ``knowledge_scope="subset"`` → ``allowed_kb_ids = <list>``
    - ``knowledge_scope=None``     → leave KB scope untouched

    P1 #9: subset scopes are validated against active KBs in the workspace.
    """
    # Build dynamic SET clause from non-None fields.
    sets: list[str] = []
    args: list = []
    if payload.name is not None:
        sets.append("name = %s")
        args.append(payload.name)
    if payload.description is not None:
        sets.append("description = %s")
        args.append(payload.description)
    if payload.status is not None:
        sets.append("status = %s")
        args.append(payload.status)

    # KB scope change?
    kb_scope_change: Any = _SENTINEL_NO_CHANGE
    if payload.knowledge_scope is not None or payload.allowed_kb_ids is not None:
        # Resolve what to write.
        if payload.knowledge_scope == "all":
            kb_scope_change = None  # set column to NULL
        elif payload.knowledge_scope == "subset":
            kb_scope_change = [str(x) for x in payload.allowed_kb_ids]
        else:
            # Legacy: allowed_kb_ids without knowledge_scope
            kb_scope_change = [str(x) for x in payload.allowed_kb_ids]

    if kb_scope_change is not _SENTINEL_NO_CHANGE:
        sets.append("allowed_kb_ids = %s")
        args.append(kb_scope_change)

    if not sets:
        raise HTTPException(400, "no fields to update")
    sets.append("updated_at = NOW()")

    # First, load the agent to check workspace admin + run KB scope validation.
    async with pool.connection() as conn:
        existing = await (await conn.execute(
            "SELECT workspace_id FROM agents WHERE id = %s", (agent_id,),
        )).fetchone()
        if not existing:
            raise HTTPException(404, "agent not found")
        await _require_workspace_admin(principal, str(existing[0]))

        # P1 #9: if we're writing a subset, validate the KBs first.
        if kb_scope_change is not _SENTINEL_NO_CHANGE and kb_scope_change is not None:
            await _validate_kb_scope(conn, str(existing[0]), kb_scope_change)

        row = await (await conn.execute(
            f"""
            UPDATE agents SET {", ".join(sets)}
            WHERE id = %s
            RETURNING id, name, description, owner_user_id, workspace_id,
                      allowed_kb_ids, status, created_at, updated_at
            """,
            (*args, agent_id),
        )).fetchone()
    cols = ["id", "name", "description", "owner_user_id", "workspace_id",
            "allowed_kb_ids", "status", "created_at", "updated_at"]
    return _row_to_agent_response(dict(zip(cols, row)))


@router.delete("/agents/{agent_id}", status_code=204)
async def delete_agent(
    agent_id: str,
    principal: Principal = Depends(get_current_principal),
) -> None:
    """Soft-delete: set status='suspended' and revoke all live keys."""
    async with pool.connection() as conn:
        existing = await (await conn.execute(
            "SELECT workspace_id FROM agents WHERE id = %s", (agent_id,),
        )).fetchone()
        if not existing:
            raise HTTPException(404, "agent not found")
        await _require_workspace_admin(principal, str(existing[0]))

        await conn.execute(
            "UPDATE agents SET status = 'suspended', updated_at = NOW() WHERE id = %s",
            (agent_id,),
        )
        await conn.execute(
            "UPDATE agent_api_keys SET revoked_at = NOW() "
            "WHERE agent_id = %s AND revoked_at IS NULL",
            (agent_id,),
        )


# =============================================================================
# API key
# =============================================================================

@router.post(
    "/agents/{agent_id}/keys",
    response_model=AgentKeyCreateResponse,
    status_code=201,
)
async def create_key(
    agent_id: str,
    payload: AgentKeyCreate,
    principal: Principal = Depends(get_current_principal),
) -> AgentKeyCreateResponse:
    async with pool.connection() as conn:
        existing = await (await conn.execute(
            "SELECT workspace_id, status FROM agents WHERE id = %s", (agent_id,),
        )).fetchone()
        if not existing:
            raise HTTPException(404, "agent not found")
        workspace_id, agent_status = existing
        await _require_workspace_admin(principal, str(workspace_id))
        if agent_status != "active":
            raise HTTPException(409, "agent is suspended; cannot issue keys")

        plaintext, key_hash, key_prefix = mcp_auth.generate_api_key()
        key_id = uuid.uuid4()
        row = await (await conn.execute(
            """
            INSERT INTO agent_api_keys
                (id, agent_id, key_hash, key_prefix, name, created_at)
            VALUES (%s, %s, %s, %s, %s, NOW())
            RETURNING id, name, key_prefix, created_at
            """,
            (str(key_id), agent_id, key_hash, key_prefix, payload.name),
        )).fetchone()

    cols = ["id", "name", "key_prefix", "created_at"]
    base = dict(zip(cols, row))
    return AgentKeyCreateResponse(
        **base,
        plaintext=plaintext,  # one-time leak
    )


@router.get(
    "/agents/{agent_id}/keys",
    response_model=List[AgentKeyListItem],
)
async def list_keys(
    agent_id: str,
    principal: Principal = Depends(get_current_principal),
) -> List[AgentKeyListItem]:
    async with pool.connection() as conn:
        existing = await (await conn.execute(
            "SELECT workspace_id FROM agents WHERE id = %s", (agent_id,),
        )).fetchone()
        if not existing:
            raise HTTPException(404, "agent not found")
        await _require_workspace_admin(principal, str(existing[0]))

        rows = await (await conn.execute(
            """
            SELECT id, name, key_prefix, created_at, last_used_at,
                   expires_at, revoked_at
            FROM agent_api_keys WHERE agent_id = %s
            ORDER BY created_at DESC
            """,
            (agent_id,),
        )).fetchall()
    cols = ["id", "name", "key_prefix", "created_at",
            "last_used_at", "expires_at", "revoked_at"]
    return [_row_to_key_list_item(dict(zip(cols, r))) for r in rows]


@router.delete("/keys/{key_id}", status_code=204)
async def revoke_key(
    key_id: str,
    principal: Principal = Depends(get_current_principal),
) -> None:
    async with pool.connection() as conn:
        existing = await (await conn.execute(
            """
            SELECT a.workspace_id
            FROM agent_api_keys k JOIN agents a ON a.id = k.agent_id
            WHERE k.id = %s
            """,
            (key_id,),
        )).fetchone()
        if not existing:
            raise HTTPException(404, "key not found")
        await _require_workspace_admin(principal, str(existing[0]))

        await conn.execute(
            "UPDATE agent_api_keys SET revoked_at = NOW() "
            "WHERE id = %s AND revoked_at IS NULL",
            (key_id,),
        )
