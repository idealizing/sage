"""HTTP transport for owner-scoped Agent and MCP-key management."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Request, Response

from sage.core.settings import settings
from sage.modules.auth.dependencies import get_current_principal
from sage.modules.knowledge.services.principal import Principal
from sage.modules.mcp_server.agent_service import (
    AgentConflict,
    AgentNotFound,
    NoAgentChanges,
    agent_service,
)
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

router = APIRouter(prefix="/sage-mcp", tags=["agents"])


@router.get("/config", response_model=McpConfigResponse)
async def get_mcp_config(request: Request) -> Response:
    configured = bool(settings.mcp_public_url)
    if configured:
        mcp_url = f"{settings.mcp_public_url.rstrip('/')}/mcp"
        fallback = None
    else:
        host = request.headers.get("host", "127.0.0.1:8888")
        mcp_url = f"{request.url.scheme or 'http'}://{host}/mcp"
        fallback = mcp_url
    body = McpConfigResponse(
        mcp_url=mcp_url,
        mcp_url_configured=configured,
        fallback_url=fallback,
    )
    headers = {} if configured else {"X-Mcp-Url-Warning": "unconfigured"}
    return Response(body.model_dump_json(), media_type="application/json", headers=headers)


@router.post("/agents", response_model=AgentResponse, status_code=201)
async def create_agent(
    payload: AgentCreate,
    principal: Principal = Depends(get_current_principal),
) -> AgentResponse:
    try:
        return await agent_service.create(principal.user_id, payload)
    except AgentConflict as exc:
        raise HTTPException(409, "同名 Agent 已存在") from exc


@router.get("/agents", response_model=list[AgentListItem])
async def list_agents(
    principal: Principal = Depends(get_current_principal),
) -> list[AgentListItem]:
    return await agent_service.list(principal.user_id)


@router.get("/agents/{agent_id}", response_model=AgentDetailResponse)
async def get_agent(
    agent_id: str,
    principal: Principal = Depends(get_current_principal),
) -> AgentDetailResponse:
    try:
        return await agent_service.get(principal.user_id, agent_id)
    except AgentNotFound as exc:
        raise HTTPException(404, "Agent 不存在") from exc


@router.patch("/agents/{agent_id}", response_model=AgentResponse)
async def update_agent(
    agent_id: str,
    payload: AgentUpdate,
    principal: Principal = Depends(get_current_principal),
) -> AgentResponse:
    try:
        return await agent_service.update(principal.user_id, agent_id, payload)
    except NoAgentChanges as exc:
        raise HTTPException(400, "没有可更新字段") from exc
    except AgentConflict as exc:
        raise HTTPException(409, "同名 Agent 已存在") from exc
    except AgentNotFound as exc:
        raise HTTPException(404, "Agent 不存在") from exc


@router.delete("/agents/{agent_id}", status_code=204)
async def delete_agent(
    agent_id: str,
    principal: Principal = Depends(get_current_principal),
) -> None:
    try:
        await agent_service.suspend(principal.user_id, agent_id)
    except AgentNotFound as exc:
        raise HTTPException(404, "Agent 不存在") from exc


@router.post("/agents/{agent_id}/keys", response_model=AgentKeyCreateResponse, status_code=201)
async def create_key(
    agent_id: str,
    payload: AgentKeyCreate,
    principal: Principal = Depends(get_current_principal),
) -> AgentKeyCreateResponse:
    try:
        return await agent_service.create_key(principal.user_id, agent_id, payload)
    except AgentNotFound as exc:
        raise HTTPException(404, "Agent 不存在") from exc


@router.get("/agents/{agent_id}/keys", response_model=list[AgentKeyListItem])
async def list_keys(
    agent_id: str,
    principal: Principal = Depends(get_current_principal),
) -> list[AgentKeyListItem]:
    try:
        return await agent_service.list_keys(principal.user_id, agent_id)
    except AgentNotFound as exc:
        raise HTTPException(404, "Agent 不存在") from exc


@router.delete("/keys/{key_id}", status_code=204)
async def revoke_key(
    key_id: str,
    principal: Principal = Depends(get_current_principal),
) -> None:
    try:
        await agent_service.revoke_key(principal.user_id, key_id)
    except AgentNotFound as exc:
        raise HTTPException(404, "密钥不存在") from exc
